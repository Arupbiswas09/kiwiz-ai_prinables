"""
Pydantic models for Kiwiz Backend API
Defines request/response schemas for the FastAPI application
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum

from pydantic import BaseModel, Field, validator, HttpUrl


class GenerationRequest(BaseModel):
    """Request model for image generation"""
    prompt: str = Field(..., min_length=3, max_length=500, description="Text prompt for image generation")
    generation_type: str = Field(..., description="Type of generation: coloring, tracing, or drawing")
    batch_size: int = Field(default=1, ge=1, le=10, description="Number of images to generate (1-10)")
    priority: bool = Field(default=False, description="Priority processing for premium users")
    style_preferences: Optional[Dict[str, Any]] = Field(default=None, description="Style customization options")
    
    @validator('prompt')
    def validate_prompt(cls, v):
        """Validate prompt for content safety"""
        # Basic content filtering - in production, use more sophisticated filtering
        forbidden_words = ['violence', 'weapon', 'inappropriate', 'adult', 'scary', 'horror']
        prompt_lower = v.lower()
        for word in forbidden_words:
            if word in prompt_lower:
                raise ValueError(f'Prompt contains inappropriate content: {word}')
        return v
    
    @validator('generation_type')
    def validate_generation_type(cls, v):
        """Validate generation type"""
        allowed_types = ['coloring', 'tracing', 'drawing']
        if v not in allowed_types:
            raise ValueError(f'Generation type must be one of: {", ".join(allowed_types)}')
        return v


class GenerationResponse(BaseModel):
    """Response model for image generation request"""
    job_id: str = Field(..., description="Unique job identifier")
    status: str = Field(..., description="Current job status")
    message: str = Field(..., description="Human-readable message")


class JobStatus(BaseModel):
    """Job status response model"""
    job_id: str
    status: str = Field(..., description="Job status: queued, processing, completed, failed")
    result_urls: Optional[List[str]] = Field(None, description="URLs to download the generated images")
    result_url: Optional[str] = Field(None, description="URL to download the generated image (deprecated, use result_urls)")
    error_message: Optional[str] = Field(None, description="Error message if job failed")
    progress: Optional[int] = Field(None, ge=0, le=100, description="Job progress percentage")
    queue_position: Optional[int] = Field(None, description="Position in queue")
    estimated_wait_time: Optional[int] = Field(None, description="Estimated wait time in seconds")
    batch_size: int = Field(default=1, description="Number of images being generated")
    completed_images: int = Field(default=0, description="Number of completed images in batch")
    created_at: Optional[datetime] = Field(None, description="Job creation timestamp")
    started_at: Optional[datetime] = Field(None, description="Job start timestamp")
    ended_at: Optional[datetime] = Field(None, description="Job completion timestamp")


class PDFRequest(BaseModel):
    """Request model for PDF generation"""
    job_ids: List[str] = Field(..., min_items=1, max_items=20, description="List of job IDs to include in PDF")
    title: Optional[str] = Field("Kiwiz Creations", max_length=100, description="Title for the PDF document")
    
    @validator('job_ids')
    def validate_job_ids(cls, v):
        """Validate job IDs"""
        if len(v) != len(set(v)):
            raise ValueError("Duplicate job IDs are not allowed")
        return v


class ComfyUIRequest(BaseModel):
    """Model for ComfyUI WebSocket request"""
    prompt: str
    generation_type: str
    workflow_id: str
    batch_size: int = Field(default=1, ge=1, le=10, description="Number of images to generate")
    
    def to_comfyui_format(self) -> dict:
        """Convert to ComfyUI API format"""
        # Enhanced workflow template with LoRA support for coloring books
        workflow = {
            "3": {
                "inputs": {
                    "text": self._get_positive_prompt(),
                    "clip": ["14", 1]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {
                    "title": "Positive (Prompt)"
                }
            },
            "4": {
                "inputs": {
                    "text": self._get_negative_prompt(),
                    "clip": ["14", 1]
                },
                "class_type": "CLIPTextEncode",
                "_meta": {
                    "title": "Negative (Prompt)"
                }
            },
            "8": {
                "inputs": {
                    "samples": ["10", 0],
                    "vae": ["13", 2]
                },
                "class_type": "VAEDecode",
                "_meta": {
                    "title": "VAE Decode"
                }
            },
            "9": {
                "inputs": {
                    "filename_prefix": f"kiwiz_{self.generation_type}",
                    "images": ["8", 0]
                },
                "class_type": "SaveImage",
                "_meta": {
                    "title": "Save Image"
                }
            },
            "10": {
                "inputs": {
                    "seed": 464265562793769,
                    "steps": 28,
                    "cfg": 8,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1,
                    "model": ["14", 0],
                    "positive": ["3", 0],
                    "negative": ["4", 0],
                    "latent_image": ["17", 0]
                },
                "class_type": "KSampler",
                "_meta": {
                    "title": "KSampler"
                }
            },
            "13": {
                "inputs": {
                    "ckpt_name": "SD-XL-Base-1.0.safetensors"
                },
                "class_type": "CheckpointLoaderSimple",
                "_meta": {
                    "title": "Load Checkpoint"
                }
            },
            "14": {
                "inputs": {
                    "lora_name": self._get_lora_name(),
                    "strength_model": 1,
                    "strength_clip": 1,
                    "model": ["13", 0],
                    "clip": ["13", 1]
                },
                "class_type": "LoraLoader",
                "_meta": {
                    "title": "Load LoRA"
                }
            },
            "17": {
                 "inputs": {
                     "width": 512,
                     "height": 512,
                     "batch_size": self.batch_size
                 },
                 "class_type": "EmptyLatentImage",
                 "_meta": {
                     "title": "Empty Latent Image"
                 }
             }
        }
        
        return {"prompt": workflow}
    
    def _get_positive_prompt(self) -> str:
        """Generate positive prompt based on generation type"""
        base_prompt = self.prompt
        
        if self.generation_type == "coloring":
            return f"ColoringBookAF, {base_prompt}, educational coloring page, thick bold outlines, basic geometric shape, centered on white background, kindergarten learning worksheet, clean design, easy to color, printable format"
        elif self.generation_type == "tracing":
            return f"tracing worksheet, dotted lines, simple shapes, {base_prompt}, educational, practice sheet, clear outlines"
        elif self.generation_type == "drawing":
            return f"children's illustration, colorful, friendly, {base_prompt}, cartoon style, bright colors, kid-friendly"
        
        return base_prompt
    
    def _get_negative_prompt(self) -> str:
        """Generate negative prompt for safety and quality"""
        if self.generation_type == "coloring":
            return "complex geometry, realistic faces, shading, color, gradient fills, thin outlines, adult mathematical concepts, multiple shapes, cluttered design, photographic, detailed expressions, shadows"
        else:
            return "nsfw, adult content, violence, scary, dark, inappropriate, realistic, photographic, complex details"
    
    def _get_lora_name(self) -> str:
        """Get LoRA model name based on generation type"""
        if self.generation_type == "coloring":
            return "c0l0ringb00k_Flux_v1_renderartist.safetensors"
        elif self.generation_type == "tracing":
            return "tracing_worksheet_v1.safetensors"  # Placeholder for future tracing LoRA
        elif self.generation_type == "drawing":
            return "kids_illustration_v1.safetensors"  # Placeholder for future drawing LoRA
        
        # Default to coloring book LoRA
        return "c0l0ringb00k_Flux_v1_renderartist.safetensors"


class ImageResult(BaseModel):
    """Model for storing image generation results"""
    job_id: str = Field(..., description="Associated job ID")
    image_path: str = Field(..., description="Local path to the generated image")
    generation_type: str = Field(..., description="Type of generation used")
    prompt: str = Field(..., description="Original prompt used")
    created_at: datetime = Field(default_factory=datetime.now, description="Creation timestamp")
    file_size: Optional[int] = Field(None, description="File size in bytes")
    image_index: int = Field(default=0, description="Index in batch generation")
    thumbnail_path: Optional[str] = Field(None, description="Path to thumbnail image")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class UploadRequest(BaseModel):
    """Request model for file uploads"""
    file_type: str = Field(..., pattern="^(image|drawing)$", description="Type of file being uploaded")
    description: Optional[str] = Field(None, max_length=500, description="Description of the upload")
    convert_to_type: str = Field(..., pattern="^(coloring|tracing|drawing)$", description="Target conversion type")
    

class UploadResponse(BaseModel):
    """Response model for file uploads"""
    upload_id: str
    file_path: str
    file_size: int
    file_type: str
    status: str = "uploaded"
    message: str = "File uploaded successfully"


class WebSocketMessage(BaseModel):
    """WebSocket message model"""
    type: str = Field(..., description="Message type: job_update, queue_update, system_message")
    data: Dict[str, Any] = Field(..., description="Message payload")
    timestamp: datetime = Field(default_factory=datetime.now)
    user_id: Optional[str] = Field(None, description="Target user ID")


class QueueUpdate(BaseModel):
    """Queue status update for WebSocket"""
    total_jobs: int
    processing_jobs: int
    queued_jobs: int
    average_wait_time: int
    user_position: Optional[int] = None
    user_estimated_wait: Optional[int] = None


class SystemStats(BaseModel):
    """System statistics"""
    active_users: int
    total_generations_today: int
    average_generation_time: float
    queue_health: str = Field(..., pattern="^(healthy|degraded|critical)$")
    gpu_utilization: Optional[float] = Field(None, ge=0, le=100)
    

class ContentSafetyResult(BaseModel):
    """Content safety check result"""
    is_safe: bool
    confidence: float = Field(..., ge=0, le=1)
    flagged_categories: List[str] = []
    suggested_alternatives: Optional[List[str]] = None