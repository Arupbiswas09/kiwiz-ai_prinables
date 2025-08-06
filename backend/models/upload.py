"""
Upload models for Kiwiz Backend
"""

from datetime import datetime
from typing import Optional
from enum import Enum
from pydantic import BaseModel, Field

class UploadStatus(str, Enum):
    """Upload status enumeration"""
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class UploadResponse(BaseModel):
    """Upload response model"""
    id: str
    filename: str
    original_filename: str
    file_path: str
    file_size: int
    file_type: str  # image, pdf
    mime_type: str
    status: UploadStatus
    description: Optional[str] = None
    upload_date: datetime
    
    class Config:
        from_attributes = True

class UploadUpdate(BaseModel):
    """Upload update model"""
    description: Optional[str] = Field(None, max_length=500)

class ProcessImageRequest(BaseModel):
    """Process image request model"""
    upload_id: str
    convert_to_type: str = Field(..., description="Type to convert to: coloring, tracing, drawing")
    
    class Config:
        schema_extra = {
            "example": {
                "upload_id": "123e4567-e89b-12d3-a456-426614174000",
                "convert_to_type": "coloring"
            }
        }