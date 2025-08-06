"""
Upload service for Kiwiz Backend
"""

import os
import uuid
import shutil
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path
from fastapi import UploadFile, HTTPException, status
from sqlalchemy.orm import Session
from PIL import Image
import mimetypes

from database import UploadDB, UserDB
from models.upload import UploadResponse, UploadStatus
from utils.config import settings

# Upload settings
UPLOAD_DIR = getattr(settings, 'UPLOAD_DIR', './uploads')
MAX_FILE_SIZE = getattr(settings, 'MAX_FILE_SIZE', 10 * 1024 * 1024)  # 10MB
ALLOWED_IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/gif', 'image/webp'}
ALLOWED_PDF_TYPES = {'application/pdf'}
ALLOWED_TYPES = ALLOWED_IMAGE_TYPES | ALLOWED_PDF_TYPES

class UploadService:
    """Upload service for handling file uploads"""
    
    @staticmethod
    def ensure_upload_dir():
        """Ensure upload directory exists"""
        Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(os.path.join(UPLOAD_DIR, 'images')).mkdir(parents=True, exist_ok=True)
        Path(os.path.join(UPLOAD_DIR, 'pdfs')).mkdir(parents=True, exist_ok=True)
        Path(os.path.join(UPLOAD_DIR, 'processed')).mkdir(parents=True, exist_ok=True)
    
    @staticmethod
    def validate_file(file: UploadFile) -> Dict[str, Any]:
        """Validate uploaded file"""
        # Check file size
        if hasattr(file, 'size') and file.size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Maximum size is {MAX_FILE_SIZE / (1024*1024):.1f}MB"
            )
        
        # Check content type
        content_type = file.content_type
        if content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File type not allowed. Allowed types: {', '.join(ALLOWED_TYPES)}"
            )
        
        # Determine file category
        if content_type in ALLOWED_IMAGE_TYPES:
            category = 'image'
            subdir = 'images'
        elif content_type in ALLOWED_PDF_TYPES:
            category = 'pdf'
            subdir = 'pdfs'
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file type"
            )
        
        return {
            'category': category,
            'subdir': subdir,
            'content_type': content_type
        }
    
    @staticmethod
    def generate_filename(original_filename: str, category: str) -> str:
        """Generate unique filename"""
        file_ext = Path(original_filename).suffix.lower()
        unique_id = str(uuid.uuid4())
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{category}_{timestamp}_{unique_id}{file_ext}"
    
    @staticmethod
    async def save_file(file: UploadFile, user_id: str, db: Session) -> UploadResponse:
        """Save uploaded file"""
        UploadService.ensure_upload_dir()
        
        # Validate file
        file_info = UploadService.validate_file(file)
        
        # Generate filename and path
        filename = UploadService.generate_filename(file.filename, file_info['category'])
        file_path = os.path.join(UPLOAD_DIR, file_info['subdir'], filename)
        
        try:
            # Save file to disk
            with open(file_path, "wb") as buffer:
                content = await file.read()
                buffer.write(content)
            
            # Get file size
            file_size = os.path.getsize(file_path)
            
            # Validate image if it's an image file
            if file_info['category'] == 'image':
                try:
                    with Image.open(file_path) as img:
                        img.verify()  # Verify it's a valid image
                except Exception as e:
                    os.remove(file_path)  # Clean up invalid file
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid image file"
                    )
            
            # Create database record
            upload_record = UploadDB(
                user_id=user_id,
                file_path=file_path,
                original_filename=file.filename,
                file_size=file_size,
                file_type=file_info['category'],
                mime_type=file_info['content_type']
            )
            
            db.add(upload_record)
            db.commit()
            db.refresh(upload_record)
            
            return UploadResponse(
                id=upload_record.id,
                filename=filename,
                original_filename=file.filename,
                file_path=file_path,
                file_size=file_size,
                file_type=file_info['category'],
                mime_type=file_info['content_type'],
                status=UploadStatus.UPLOADED,
                upload_date=upload_record.created_at
            )
            
        except Exception as e:
            # Clean up file if database operation fails
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to save file: {str(e)}"
            )
    
    @staticmethod
    async def save_multiple_files(files: List[UploadFile], user_id: str, db: Session) -> List[UploadResponse]:
        """Save multiple uploaded files"""
        if len(files) > 10:  # Limit to 10 files per upload
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Too many files. Maximum 10 files per upload"
            )
        
        results = []
        for file in files:
            try:
                result = await UploadService.save_file(file, user_id, db)
                results.append(result)
            except Exception as e:
                # Continue with other files, but log the error
                print(f"Failed to upload {file.filename}: {str(e)}")
                continue
        
        return results
    
    @staticmethod
    def get_user_uploads(user_id: str, skip: int = 0, limit: int = 20, db: Session = None) -> List[UploadResponse]:
        """Get user's uploads"""
        uploads = db.query(UploadDB).filter(
            UploadDB.user_id == user_id
        ).order_by(UploadDB.created_at.desc()).offset(skip).limit(limit).all()
        
        results = []
        for upload in uploads:
            results.append(UploadResponse(
                id=upload.id,
                filename=os.path.basename(upload.file_path),
                original_filename=upload.original_filename,
                file_path=upload.file_path,
                file_size=upload.file_size,
                file_type=upload.file_type,
                mime_type=upload.mime_type,
                status=UploadStatus(upload.status),
                description=upload.description,
                upload_date=upload.created_at
            ))
        
        return results
    
    @staticmethod
    def get_upload(upload_id: str, user_id: str, db: Session) -> UploadResponse:
        """Get specific upload"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id
        ).first()
        
        if not upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        return UploadResponse(
            id=upload.id,
            filename=os.path.basename(upload.file_path),
            original_filename=upload.original_filename,
            file_path=upload.file_path,
            file_size=upload.file_size,
            file_type=upload.file_type,
            mime_type=upload.mime_type,
            status=UploadStatus(upload.status),
            description=upload.description,
            upload_date=upload.created_at
        )
    
    @staticmethod
    def delete_upload(upload_id: str, user_id: str, db: Session) -> bool:
        """Delete upload"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id
        ).first()
        
        if not upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        # Delete file from disk
        try:
            if os.path.exists(upload.file_path):
                os.remove(upload.file_path)
            if upload.processed_file_path and os.path.exists(upload.processed_file_path):
                os.remove(upload.processed_file_path)
        except Exception as e:
            print(f"Warning: Could not delete files: {e}")
        
        # Delete database record
        db.delete(upload)
        db.commit()
        
        return True
    
    @staticmethod
    def update_upload_description(upload_id: str, user_id: str, description: str, db: Session) -> UploadResponse:
        """Update upload description"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id
        ).first()
        
        if not upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        upload.description = description
        db.commit()
        db.refresh(upload)
        
        return UploadResponse(
            id=upload.id,
            filename=os.path.basename(upload.file_path),
            original_filename=upload.original_filename,
            file_path=upload.file_path,
            file_size=upload.file_size,
            file_type=upload.file_type,
            mime_type=upload.mime_type,
            status=UploadStatus(upload.status),
            description=upload.description,
            upload_date=upload.created_at
        )
    
    @staticmethod
    def process_image_to_coloring_page(upload_id: str, user_id: str, db: Session) -> str:
        """Process uploaded image to create coloring page"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id,
            UploadDB.file_type == 'image'
        ).first()
        
        if not upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Image upload not found"
            )
        
        if not os.path.exists(upload.file_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Image file not found"
            )
        
        try:
            # Update status to processing
            upload.status = "processing"
            db.commit()
            
            # Process image (simplified edge detection)
            with Image.open(upload.file_path) as img:
                # Convert to grayscale
                gray_img = img.convert('L')
                
                # Simple edge detection (you can enhance this with more sophisticated algorithms)
                from PIL import ImageFilter
                edges = gray_img.filter(ImageFilter.FIND_EDGES)
                
                # Invert colors to get black lines on white background
                inverted = Image.eval(edges, lambda x: 255 - x)
                
                # Save processed image
                processed_filename = f"processed_{os.path.basename(upload.file_path)}"
                processed_path = os.path.join(UPLOAD_DIR, 'processed', processed_filename)
                inverted.save(processed_path)
                
                # Update database
                upload.processed_file_path = processed_path
                upload.status = "completed"
                db.commit()
                
                return processed_path
                
        except Exception as e:
            upload.status = "failed"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to process image: {str(e)}"
            )
    
    @staticmethod
    def update_upload(db: Session, upload_id: str, upload_update, user_id: str) -> UploadResponse:
        """Update upload with new data"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id
        ).first()
        
        if not upload:
            return None
        
        # Update description if provided
        if hasattr(upload_update, 'description') and upload_update.description is not None:
            upload.description = upload_update.description
        
        db.commit()
        db.refresh(upload)
        
        return UploadResponse(
            id=upload.id,
            filename=os.path.basename(upload.file_path),
            original_filename=upload.original_filename,
            file_path=upload.file_path,
            file_size=upload.file_size,
            file_type=upload.file_type,
            mime_type=upload.mime_type,
            status=UploadStatus(upload.status),
            description=upload.description,
            upload_date=upload.created_at
        )
    
    @staticmethod
    def process_image(db: Session, upload_id: str, conversion_type: str, user_id: str) -> UploadResponse:
        """Process uploaded image based on conversion type"""
        upload = db.query(UploadDB).filter(
            UploadDB.id == upload_id,
            UploadDB.user_id == user_id,
            UploadDB.file_type == 'image'
        ).first()
        
        if not upload:
            return None
        
        if not os.path.exists(upload.file_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Image file not found"
            )
        
        try:
            # Update status to processing
            upload.status = "processing"
            db.commit()
            
            # Process based on conversion type
            if conversion_type == "coloring":
                processed_path = UploadService._process_to_coloring_page(upload.file_path)
            elif conversion_type == "tracing":
                processed_path = UploadService._process_to_tracing_sheet(upload.file_path)
            else:
                # Default to coloring page
                processed_path = UploadService._process_to_coloring_page(upload.file_path)
            
            # Update database
            upload.processed_file_path = processed_path
            upload.status = "completed"
            db.commit()
            db.refresh(upload)
            
            return UploadResponse(
                id=upload.id,
                filename=os.path.basename(upload.file_path),
                original_filename=upload.original_filename,
                file_path=upload.file_path,
                file_size=upload.file_size,
                file_type=upload.file_type,
                mime_type=upload.mime_type,
                status=UploadStatus(upload.status),
                description=upload.description,
                upload_date=upload.created_at,
                processed_file_path=processed_path
            )
            
        except Exception as e:
            upload.status = "failed"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to process image: {str(e)}"
            )
    
    @staticmethod
    def _process_to_coloring_page(file_path: str) -> str:
        """Convert image to coloring page"""
        with Image.open(file_path) as img:
            # Convert to grayscale
            gray_img = img.convert('L')
            
            # Simple edge detection
            from PIL import ImageFilter
            edges = gray_img.filter(ImageFilter.FIND_EDGES)
            
            # Invert colors to get black lines on white background
            inverted = Image.eval(edges, lambda x: 255 - x)
            
            # Save processed image
            processed_filename = f"coloring_{os.path.basename(file_path)}"
            processed_path = os.path.join(UPLOAD_DIR, 'processed', processed_filename)
            inverted.save(processed_path)
            
            return processed_path
    
    @staticmethod
    def _process_to_tracing_sheet(file_path: str) -> str:
        """Convert image to tracing sheet"""
        with Image.open(file_path) as img:
            # Convert to grayscale and apply lighter edge detection for tracing
            gray_img = img.convert('L')
            
            # Lighter edge detection for tracing
            from PIL import ImageFilter, ImageEnhance
            edges = gray_img.filter(ImageFilter.EDGE_ENHANCE_MORE)
            
            # Reduce contrast to make lines lighter for tracing
            enhancer = ImageEnhance.Contrast(edges)
            lighter = enhancer.enhance(0.5)
            
            # Save processed image
            processed_filename = f"tracing_{os.path.basename(file_path)}"
            processed_path = os.path.join(UPLOAD_DIR, 'processed', processed_filename)
            lighter.save(processed_path)
            
            return processed_path
    
    @staticmethod
    def get_supported_formats() -> Dict[str, Any]:
        """Get supported file formats and conversion types"""
        return {
            "supported_formats": [
                "image/jpeg",
                "image/png", 
                "image/gif",
                "image/webp"
            ],
            "conversion_types": [
                {
                    "type": "coloring",
                    "description": "Convert drawing to coloring page outline"
                },
                {
                    "type": "tracing",
                    "description": "Convert drawing to tracing worksheet"
                }
            ],
            "max_file_size": f"{MAX_FILE_SIZE / (1024*1024):.1f}MB",
            "recommended_dimensions": "1024x1024 pixels or smaller"
        }
    
    @staticmethod
    def cleanup_old_uploads(days: int = 30, db: Session = None):
        """Clean up old uploads"""
        from datetime import timedelta
        
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        old_uploads = db.query(UploadDB).filter(
            UploadDB.created_at < cutoff_date
        ).all()
        
        for upload in old_uploads:
            try:
                # Delete files
                if os.path.exists(upload.file_path):
                    os.remove(upload.file_path)
                if upload.processed_file_path and os.path.exists(upload.processed_file_path):
                    os.remove(upload.processed_file_path)
                
                # Delete database record
                db.delete(upload)
            except Exception as e:
                print(f"Warning: Could not delete upload {upload.id}: {e}")
        
        db.commit()
        print(f"Cleaned up {len(old_uploads)} old uploads")