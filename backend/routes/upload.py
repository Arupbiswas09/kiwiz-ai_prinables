"""
Upload Routes for Kiwiz Backend
Handles file uploads, image processing, and conversion
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from typing import Optional, List

from models.upload import UploadResponse, UploadUpdate, ProcessImageRequest
from services.upload import UploadService
from services.auth import get_current_active_user
from database import get_db
import structlog

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/upload", tags=["upload"])

@router.post("/", response_model=UploadResponse)
def upload_file(
    file: UploadFile = File(...),
    description: Optional[str] = Form(None, description="File description"),
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Upload a file"""
    try:
        upload_response = UploadService.save_file(db, file, current_user.id, description)
        
        logger.info(f"File uploaded successfully: {upload_response.id} by user {current_user.id}")
        return upload_response
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File upload failed"
        )

@router.get("/", response_model=List[UploadResponse])
def get_user_uploads(
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get all uploads for current user"""
    try:
        uploads = UploadService.get_user_uploads(db, current_user.id)
        
        logger.info(f"User uploads requested: {current_user.id}")
        return uploads
        
    except Exception as e:
        logger.error(f"Error getting user uploads: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get uploads"
        )

@router.get("/{upload_id}", response_model=UploadResponse)
def get_upload_info(
    upload_id: str,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get information about an uploaded file"""
    try:
        upload_info = UploadService.get_upload(db, upload_id, current_user.id)
        
        if not upload_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        return upload_info
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting upload info: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get upload information"
        )

@router.delete("/{upload_id}")
def delete_upload(
    upload_id: str,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete an uploaded file"""
    try:
        success = UploadService.delete_upload(db, upload_id, current_user.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        logger.info(f"Upload deleted: {upload_id} by user {current_user.id}")
        return {"message": "Upload deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting upload: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete upload"
        )

@router.put("/{upload_id}", response_model=UploadResponse)
def update_upload(
    upload_id: str,
    upload_update: UploadUpdate,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Update upload description"""
    try:
        updated_upload = UploadService.update_upload(
            db, upload_id, upload_update, current_user.id
        )
        
        if not updated_upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        logger.info(f"Upload updated: {upload_id} by user {current_user.id}")
        return updated_upload
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating upload: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update upload"
        )

@router.post("/{upload_id}/process", response_model=UploadResponse)
def process_image(
    upload_id: str,
    process_request: ProcessImageRequest,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Process uploaded image into coloring page"""
    try:
        processed_upload = UploadService.process_image(
            db, upload_id, process_request.conversion_type, current_user.id
        )
        
        if not processed_upload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upload not found"
            )
        
        logger.info(f"Image processed: {upload_id} by user {current_user.id}")
        return processed_upload
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing image: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process image"
        )

@router.get("/formats")
def get_supported_formats():
    """Get supported file formats and conversion types"""
    try:
        formats = UploadService.get_supported_formats()
        return formats
        
    except Exception as e:
        logger.error(f"Error getting supported formats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get supported formats"
        )

@router.post("/batch")
def batch_upload(
    files: List[UploadFile] = File(...),
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Upload multiple files at once"""
    try:
        # Validate file count
        if len(files) > 10:  # Limit to 10 files per batch
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum 10 files allowed per batch"
            )
        
        results = []
        for file in files:
            try:
                # Save file using the service
                upload_response = UploadService.save_file(db, file, current_user.id)
                results.append({
                    "filename": file.filename,
                    "status": "success",
                    "upload": upload_response
                })
                
            except Exception as e:
                results.append({
                    "filename": file.filename,
                    "status": "error",
                    "reason": str(e)
                })
        
        logger.info(f"Batch upload completed: {len(files)} files by user {current_user.id}")
        return {"results": results}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in batch upload: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process batch upload"
        )