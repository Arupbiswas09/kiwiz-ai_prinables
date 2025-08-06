"""
Upload Service for Kiwiz Backend
Handles file uploads, processing, and conversion for children's drawings
"""

import os
import uuid
import shutil
from typing import Optional, List, Tuple
from datetime import datetime
from PIL import Image, ImageEnhance, ImageFilter
import aiofiles

from models.schemas import UploadRequest, UploadResponse
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

class UploadService:
    """Service for handling file uploads and processing"""
    
    def __init__(self):
        self.upload_dir = os.path.join(settings.OUTPUT_DIR, "uploads")
        self.processed_dir = os.path.join(settings.OUTPUT_DIR, "processed")
        self.allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}
        self.max_file_size = settings.MAX_FILE_SIZE  # 10MB default
        
        # Create directories if they don't exist
        os.makedirs(self.upload_dir, exist_ok=True)
        os.makedirs(self.processed_dir, exist_ok=True)
    
    async def save_uploaded_file(self, file_content: bytes, filename: str, 
                               upload_request: UploadRequest) -> UploadResponse:
        """Save uploaded file and return upload response"""
        try:
            # Validate file
            await self._validate_file(file_content, filename)
            
            # Generate unique upload ID and filename
            upload_id = str(uuid.uuid4())
            file_extension = os.path.splitext(filename)[1].lower()
            safe_filename = f"{upload_id}{file_extension}"
            file_path = os.path.join(self.upload_dir, safe_filename)
            
            # Save file
            async with aiofiles.open(file_path, 'wb') as f:
                await f.write(file_content)
            
            # Get file size
            file_size = len(file_content)
            
            # Process image if needed
            processed_path = await self._process_uploaded_image(
                file_path, upload_request.convert_to_type
            )
            
            logger.info(f"File uploaded successfully: {upload_id}")
            
            return UploadResponse(
                upload_id=upload_id,
                file_path=processed_path or file_path,
                file_size=file_size,
                file_type=upload_request.file_type,
                status="uploaded",
                message="File uploaded and processed successfully"
            )
            
        except Exception as e:
            logger.error(f"Error saving uploaded file: {str(e)}")
            raise
    
    async def process_drawing_to_coloring(self, image_path: str) -> str:
        """Convert a drawing to a coloring page outline"""
        try:
            # Load image
            with Image.open(image_path) as img:
                # Convert to RGB if necessary
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Resize if too large
                max_size = (1024, 1024)
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
                
                # Convert to grayscale
                gray_img = img.convert('L')
                
                # Enhance contrast
                enhancer = ImageEnhance.Contrast(gray_img)
                enhanced_img = enhancer.enhance(2.0)
                
                # Apply edge detection
                edges = enhanced_img.filter(ImageFilter.FIND_EDGES)
                
                # Invert colors (black lines on white background)
                inverted = Image.eval(edges, lambda x: 255 - x)
                
                # Apply threshold to create clean lines
                threshold = 128
                binary = inverted.point(lambda x: 255 if x > threshold else 0, mode='1')
                
                # Convert back to RGB for consistency
                final_img = binary.convert('RGB')
                
                # Save processed image
                processed_filename = f"coloring_{os.path.basename(image_path)}"
                processed_path = os.path.join(self.processed_dir, processed_filename)
                final_img.save(processed_path, 'PNG', quality=95)
                
                logger.info(f"Drawing converted to coloring page: {processed_path}")
                return processed_path
                
        except Exception as e:
            logger.error(f"Error processing drawing to coloring: {str(e)}")
            raise
    
    async def process_drawing_to_tracing(self, image_path: str) -> str:
        """Convert a drawing to a tracing worksheet"""
        try:
            with Image.open(image_path) as img:
                # Convert to RGB if necessary
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Resize to standard worksheet size
                worksheet_size = (800, 600)
                img = img.resize(worksheet_size, Image.Resampling.LANCZOS)
                
                # Convert to grayscale
                gray_img = img.convert('L')
                
                # Create dotted line effect
                dotted_img = self._create_dotted_outline(gray_img)
                
                # Save processed image
                processed_filename = f"tracing_{os.path.basename(image_path)}"
                processed_path = os.path.join(self.processed_dir, processed_filename)
                dotted_img.save(processed_path, 'PNG', quality=95)
                
                logger.info(f"Drawing converted to tracing worksheet: {processed_path}")
                return processed_path
                
        except Exception as e:
            logger.error(f"Error processing drawing to tracing: {str(e)}")
            raise
    
    async def enhance_drawing(self, image_path: str) -> str:
        """Enhance a children's drawing with AI-style improvements"""
        try:
            with Image.open(image_path) as img:
                # Convert to RGB if necessary
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Resize if too large
                max_size = (1024, 1024)
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
                
                # Enhance colors
                color_enhancer = ImageEnhance.Color(img)
                enhanced_img = color_enhancer.enhance(1.3)
                
                # Enhance contrast
                contrast_enhancer = ImageEnhance.Contrast(enhanced_img)
                enhanced_img = contrast_enhancer.enhance(1.2)
                
                # Enhance sharpness
                sharpness_enhancer = ImageEnhance.Sharpness(enhanced_img)
                enhanced_img = sharpness_enhancer.enhance(1.1)
                
                # Apply slight smoothing
                smoothed_img = enhanced_img.filter(ImageFilter.SMOOTH_MORE)
                
                # Save processed image
                processed_filename = f"enhanced_{os.path.basename(image_path)}"
                processed_path = os.path.join(self.processed_dir, processed_filename)
                smoothed_img.save(processed_path, 'PNG', quality=95)
                
                logger.info(f"Drawing enhanced: {processed_path}")
                return processed_path
                
        except Exception as e:
            logger.error(f"Error enhancing drawing: {str(e)}")
            raise
    
    async def get_upload_info(self, upload_id: str) -> Optional[dict]:
        """Get information about an uploaded file"""
        try:
            # Find file with upload_id
            for filename in os.listdir(self.upload_dir):
                if filename.startswith(upload_id):
                    file_path = os.path.join(self.upload_dir, filename)
                    file_stats = os.stat(file_path)
                    
                    return {
                        "upload_id": upload_id,
                        "file_path": file_path,
                        "file_size": file_stats.st_size,
                        "created_at": datetime.fromtimestamp(file_stats.st_ctime),
                        "modified_at": datetime.fromtimestamp(file_stats.st_mtime)
                    }
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting upload info: {str(e)}")
            return None
    
    async def delete_upload(self, upload_id: str) -> bool:
        """Delete an uploaded file"""
        try:
            # Find and delete file with upload_id
            for filename in os.listdir(self.upload_dir):
                if filename.startswith(upload_id):
                    file_path = os.path.join(self.upload_dir, filename)
                    os.remove(file_path)
                    logger.info(f"Upload deleted: {upload_id}")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error deleting upload: {str(e)}")
            return False
    
    async def cleanup_old_uploads(self, days: int = 7) -> int:
        """Clean up uploads older than specified days"""
        try:
            deleted_count = 0
            cutoff_time = datetime.now().timestamp() - (days * 24 * 60 * 60)
            
            for directory in [self.upload_dir, self.processed_dir]:
                for filename in os.listdir(directory):
                    file_path = os.path.join(directory, filename)
                    if os.path.getctime(file_path) < cutoff_time:
                        os.remove(file_path)
                        deleted_count += 1
            
            logger.info(f"Cleaned up {deleted_count} old upload files")
            return deleted_count
            
        except Exception as e:
            logger.error(f"Error cleaning up old uploads: {str(e)}")
            return 0
    
    # Private helper methods
    async def _validate_file(self, file_content: bytes, filename: str) -> None:
        """Validate uploaded file"""
        # Check file size
        if len(file_content) > self.max_file_size:
            raise ValueError(f"File size exceeds maximum allowed size of {self.max_file_size} bytes")
        
        # Check file extension
        file_extension = os.path.splitext(filename)[1].lower()
        if file_extension not in self.allowed_extensions:
            raise ValueError(f"File type not allowed. Allowed types: {', '.join(self.allowed_extensions)}")
        
        # Validate image content
        try:
            with Image.open(io.BytesIO(file_content)) as img:
                img.verify()
        except Exception:
            raise ValueError("Invalid image file")
    
    async def _process_uploaded_image(self, file_path: str, convert_to_type: str) -> Optional[str]:
        """Process uploaded image based on conversion type"""
        try:
            if convert_to_type == "coloring":
                return await self.process_drawing_to_coloring(file_path)
            elif convert_to_type == "tracing":
                return await self.process_drawing_to_tracing(file_path)
            elif convert_to_type == "drawing":
                return await self.enhance_drawing(file_path)
            else:
                return None
                
        except Exception as e:
            logger.error(f"Error processing uploaded image: {str(e)}")
            return None
    
    def _create_dotted_outline(self, gray_img: Image.Image) -> Image.Image:
        """Create dotted line outline for tracing worksheets"""
        try:
            # Find edges
            edges = gray_img.filter(ImageFilter.FIND_EDGES)
            
            # Create dotted pattern
            width, height = edges.size
            dotted = Image.new('RGB', (width, height), 'white')
            
            # Convert edges to array for processing
            edge_data = list(edges.getdata())
            dotted_data = []
            
            for i, pixel in enumerate(edge_data):
                x = i % width
                y = i // width
                
                # Create dotted pattern (every 3rd pixel)
                if pixel > 50 and (x + y) % 3 == 0:
                    dotted_data.append((0, 0, 0))  # Black dot
                else:
                    dotted_data.append((255, 255, 255))  # White background
            
            dotted.putdata(dotted_data)
            return dotted
            
        except Exception as e:
            logger.error(f"Error creating dotted outline: {str(e)}")
            return gray_img.convert('RGB')

# Import io for BytesIO
import io