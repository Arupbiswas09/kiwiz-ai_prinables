"""
Kiwiz Backend - FastAPI Application
AI-powered printable generator for kids (coloring pages, tracing sheets, and drawing illustrations)
"""

import os
import logging
import uuid
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import redis
from rq import Queue
import uvicorn

from models.schemas import GenerationRequest, GenerationResponse, JobStatus, PDFRequest
from utils.config import settings
from utils.rate_limiter import RateLimiter
from utils.logger import setup_logger
from queue_worker import generate_image_task
from utils.pdf_generator import create_combined_pdf

# Import services
from services.auth import AuthService, get_current_user_optional
from services.websocket_service import WebSocketManager
from services.content_safety_service import ContentSafetyService
from database import get_db

# Import routes
from routes import auth, gallery, upload

# Setup logging
logger = setup_logger(__name__)

# Redis connection
redis_client = redis.Redis.from_url(settings.REDIS_URL)
queue = Queue('image_generation', connection=redis_client)

# Rate limiter
rate_limiter = RateLimiter(redis_client, max_requests=settings.MAX_CONCURRENT_JOBS)

# Initialize services
websocket_manager = WebSocketManager(redis_client)
content_safety_service = ContentSafetyService()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    logger.info("Starting Kiwiz Backend API")
    
    # Create necessary directories
    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
    os.makedirs(settings.TEMP_DIR, exist_ok=True)
    
    # Test Redis connection
    try:
        redis_client.ping()
        logger.info("Redis connection established")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        logger.warning("Running in development mode without Redis")
    
    yield
    
    logger.info("Shutting down Kiwiz Backend API")

# FastAPI app
app = FastAPI(
    title="Kiwiz Backend API",
    description="AI-powered printable generator for kids",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for serving generated images
app.mount("/static", StaticFiles(directory=settings.OUTPUT_DIR), name="static")

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["authentication"])
app.include_router(gallery.router, prefix="/gallery", tags=["gallery"])
app.include_router(upload.router, prefix="/upload", tags=["upload"])

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, user_id: Optional[str] = None):
    """WebSocket endpoint for real-time updates"""
    await websocket_manager.connect(websocket, user_id)
    try:
        while True:
            # Keep connection alive and handle incoming messages
            data = await websocket.receive_text()
            # Echo back for now - can be extended for specific message handling
            await websocket_manager.send_personal_message(
                {"type": "echo", "data": data}, 
                websocket
            )
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        websocket_manager.disconnect(websocket)

@app.get("/")
async def root():
    """Health check endpoint"""
    return {"message": "Kiwiz Backend API is running", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    """Detailed health check"""
    try:
        # Check Redis connection
        redis_client.ping()
        redis_status = "healthy"
    except Exception as e:
        redis_status = f"unhealthy: {str(e)}"
    
    # Check queue status
    queue_size = len(queue)
    
    return {
        "status": "healthy" if redis_status == "healthy" else "degraded",
        "redis": redis_status,
        "queue_size": queue_size,
        "max_concurrent_jobs": settings.MAX_CONCURRENT_JOBS
    }

@app.post("/generate", response_model=GenerationResponse)
async def generate_image(
    request: GenerationRequest,
    background_tasks: BackgroundTasks,
    current_user: Optional[dict] = Depends(get_current_user_optional)
):
    """
    Generate an AI image based on the prompt and type
    """
    try:
        # Content safety check
        safety_result = await content_safety_service.check_prompt_safety(request.prompt)
        if not safety_result.is_safe:
            raise HTTPException(
                status_code=400,
                detail=f"Content not allowed: {', '.join(safety_result.flagged_categories)}"
            )
        
        # Check rate limit (different limits for authenticated vs anonymous users)
        user_id = current_user.get("user_id") if current_user else None
        if not await rate_limiter.allow_request(user_id):
            raise HTTPException(
                status_code=429,
                detail="Too many concurrent requests. Please try again later."
            )
        
        # Validate generation type
        if request.generation_type not in ["coloring", "tracing", "drawing"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid generation type. Must be 'coloring', 'tracing', or 'drawing'"
            )
        
        # Check batch size limits based on user subscription
        max_batch_size = 10 if current_user and current_user.get("subscription_status") == "premium" else 5
        if request.batch_size > max_batch_size:
            raise HTTPException(
                status_code=400,
                detail=f"Batch size exceeds limit. Maximum allowed: {max_batch_size}"
            )
        
        # Determine priority based on user subscription
        priority = "high" if current_user and current_user.get("subscription_status") == "premium" else "normal"
        
        # Enqueue the job with enhanced parameters
        job = queue.enqueue(
            generate_image_task,
            request.prompt,
            request.generation_type,
            request.batch_size,
            request.style_preferences,
            user_id,
            priority,
            job_timeout=settings.JOB_TIMEOUT,
            retry=3
        )
        
        logger.info(f"Job {job.id} enqueued for user {user_id}, type: {request.generation_type}, batch: {request.batch_size}")
        
        # Send WebSocket notification
        if user_id:
            await websocket_manager.send_job_update(user_id, {
                "job_id": job.id,
                "status": "queued",
                "batch_size": request.batch_size,
                "generation_type": request.generation_type
            })
        
        # Update user usage if authenticated
        # Note: User usage tracking can be implemented in the AuthService if needed
        
        return GenerationResponse(
            job_id=job.id,
            status="queued",
            message="Image generation job has been queued",
            batch_size=request.batch_size,
            estimated_wait_time=await _calculate_wait_time(priority)
        )
        
    except Exception as e:
        logger.error(f"Error in generate_image: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/status/{job_id}", response_model=JobStatus)
async def get_job_status(job_id: str, current_user: Optional[dict] = Depends(get_current_user_optional)):
    """
    Get the status of a generation job
    """
    try:
        job = queue.fetch_job(job_id)
        
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        status = "unknown"
        result_urls = []
        error_message = None
        progress = 0
        queue_position = None
        estimated_wait_time = None
        batch_size = 1
        completed_images = 0
        
        if job.is_queued:
            status = "queued"
            queue_position = await _get_queue_position(job_id)
            estimated_wait_time = await _calculate_wait_time("normal")  # Default priority
        elif job.is_started:
            status = "processing"
            # Get progress from job meta if available
            progress = job.meta.get("progress", 0) if job.meta else 0
            batch_size = job.meta.get("batch_size", 1) if job.meta else 1
            completed_images = job.meta.get("completed_images", 0) if job.meta else 0
        elif job.is_finished:
            status = "completed"
            progress = 100
            if job.result:
                # Handle both single and batch results
                if isinstance(job.result, dict):
                    if "image_paths" in job.result:
                        # Batch result
                        result_urls = [f"/result/{job_id}?index={i}" for i in range(len(job.result["image_paths"]))]
                        batch_size = len(job.result["image_paths"])
                        completed_images = batch_size
                    elif "image_path" in job.result:
                        # Single result
                        result_urls = [f"/result/{job_id}"]
                        completed_images = 1
        elif job.is_failed:
            status = "failed"
            error_message = str(job.exc_info) if job.exc_info else "Unknown error"
        
        return JobStatus(
            job_id=job_id,
            status=status,
            result_urls=result_urls,
            error_message=error_message,
            created_at=job.created_at,
            started_at=job.started_at,
            ended_at=job.ended_at,
            progress=progress,
            queue_position=queue_position,
            estimated_wait_time=estimated_wait_time,
            batch_size=batch_size,
            completed_images=completed_images
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting job status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/result/{job_id}")
async def get_result_image(job_id: str, index: Optional[int] = None, download: bool = False):
    """
    Get the generated image result (supports batch results with index)
    """
    try:
        job = queue.fetch_job(job_id)
        
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        if not job.is_finished:
            raise HTTPException(status_code=400, detail="Job is not completed yet")
        
        if not job.result:
            raise HTTPException(status_code=404, detail="No result available")
        
        # Handle both single and batch results
        image_path = None
        image_index = index or 0
        
        if isinstance(job.result, dict):
            if "image_paths" in job.result:
                # Batch result
                image_paths = job.result["image_paths"]
                if image_index >= len(image_paths):
                    raise HTTPException(status_code=404, detail="Image index out of range")
                image_path = image_paths[image_index]
            elif "image_path" in job.result:
                # Single result
                if image_index > 0:
                    raise HTTPException(status_code=404, detail="Only one image available")
                image_path = job.result["image_path"]
        
        if not image_path or not os.path.exists(image_path):
            raise HTTPException(status_code=404, detail="Generated image not found")
        
        if download:
            filename = f"kiwiz_generated_{job_id}"
            if index is not None:
                filename += f"_{index}"
            filename += ".png"
            
            return FileResponse(
                image_path,
                media_type="image/png",
                filename=filename
            )
        else:
            # Return image as base64
            import base64
            with open(image_path, "rb") as image_file:
                image_data = base64.b64encode(image_file.read()).decode()
            
            return JSONResponse({
                "job_id": job_id,
                "image_index": image_index,
                "image_data": f"data:image/png;base64,{image_data}",
                "image_url": f"/static/{os.path.basename(image_path)}",
                "thumbnail_path": f"/static/thumbnails/{os.path.basename(image_path)}"
            })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting result image: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pdf")
async def create_pdf(request: PDFRequest):
    """
    Create a combined PDF from multiple job results
    """
    try:
        # Validate all job IDs and collect image paths
        image_paths = []
        
        for job_id in request.job_ids:
            job = queue.fetch_job(job_id)
            
            if not job:
                raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
            
            if not job.is_finished or not job.result:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Job {job_id} is not completed or has no result"
                )
            
            image_path = job.result.get("image_path")
            if not image_path or not os.path.exists(image_path):
                raise HTTPException(
                    status_code=404, 
                    detail=f"Image for job {job_id} not found"
                )
            
            image_paths.append(image_path)
        
        # Generate PDF
        pdf_path = create_combined_pdf(image_paths, request.title or "Kiwiz Creations")
        
        return FileResponse(
            pdf_path,
            media_type="application/pdf",
            filename=f"{request.title or 'kiwiz_creations'}.pdf"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating PDF: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/queue/stats")
async def get_queue_stats():
    """
    Get queue statistics (admin endpoint)
    """
    try:
        return {
            "queued_jobs": len(queue),
            "failed_jobs": len(queue.failed_job_registry),
            "finished_jobs": len(queue.finished_job_registry),
            "started_jobs": len(queue.started_job_registry),
            "max_concurrent_jobs": settings.MAX_CONCURRENT_JOBS
        }
    except Exception as e:
        logger.error(f"Error getting queue stats: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/test-generate", response_model=GenerationResponse)
async def test_generate_image(request: GenerationRequest):
    """
    Test endpoint for generating mock images without ComfyUI
    """
    try:
        # Create a simple mock job that completes immediately
        job_id = str(uuid.uuid4())
        
        # Create a simple test image
        from PIL import Image, ImageDraw, ImageFont
        import os
        
        # Create output directory if it doesn't exist
        os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
        
        # Create a simple test image
        img = Image.new('RGB', (512, 512), color='white')
        draw = ImageDraw.Draw(img)
        
        # Draw some simple content based on generation type
        if request.generation_type == "coloring":
            # Draw simple black outlines
            draw.rectangle([50, 50, 462, 462], outline='black', width=3)
            draw.ellipse([150, 150, 362, 362], outline='black', width=3)
            draw.text((200, 250), "Coloring Page", fill='black')
        elif request.generation_type == "tracing":
            # Draw dotted lines
            for i in range(50, 462, 20):
                draw.line([(i, 50), (i, 462)], fill='gray', width=1)
                draw.line([(50, i), (462, i)], fill='gray', width=1)
            draw.text((200, 250), "Tracing Sheet", fill='gray')
        else:  # drawing
            # Draw colorful illustration
            draw.rectangle([50, 50, 462, 462], fill='lightblue', outline='blue', width=3)
            draw.ellipse([150, 150, 362, 362], fill='yellow', outline='orange', width=3)
            draw.text((200, 250), "Drawing", fill='red')
        
        # Save the image
        image_filename = f"test_{job_id}_{request.generation_type}.png"
        image_path = os.path.join(settings.OUTPUT_DIR, image_filename)
        img.save(image_path)
        
        # Store the result in a simple in-memory store for testing
        if not hasattr(app.state, 'test_jobs'):
            app.state.test_jobs = {}
        
        app.state.test_jobs[job_id] = {
            "status": "completed",
            "image_path": image_path,
            "generation_type": request.generation_type,
            "prompt": request.prompt,
            "created_at": datetime.now()
        }
        
        logger.info(f"Test job {job_id} completed for type: {request.generation_type}")
        
        return GenerationResponse(
            job_id=job_id,
            status="completed",
            message="Test image generated successfully",
            batch_size=1,
            estimated_wait_time=0
        )
        
    except Exception as e:
        logger.error(f"Error in test_generate_image: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/test-status/{job_id}", response_model=JobStatus)
async def get_test_job_status(job_id: str):
    """
    Get the status of a test generation job
    """
    try:
        if not hasattr(app.state, 'test_jobs') or job_id not in app.state.test_jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        
        job_data = app.state.test_jobs[job_id]
        
        return JobStatus(
            job_id=job_id,
            status=job_data["status"],
            result_urls=[f"/test-result/{job_id}"] if job_data["status"] == "completed" else [],
            error_message=None,
            created_at=job_data["created_at"],
            started_at=job_data["created_at"],
            ended_at=job_data["created_at"],
            progress=100,
            queue_position=None,
            estimated_wait_time=0,
            batch_size=1,
            completed_images=1
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting test job status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/test-result/{job_id}")
async def get_test_result_image(job_id: str, download: bool = False):
    """
    Get the test generated image result
    """
    try:
        if not hasattr(app.state, 'test_jobs') or job_id not in app.state.test_jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        
        job_data = app.state.test_jobs[job_id]
        image_path = job_data["image_path"]
        
        if not os.path.exists(image_path):
            raise HTTPException(status_code=404, detail="Generated image not found")
        
        if download:
            filename = f"kiwiz_test_{job_id}.png"
            return FileResponse(
                image_path,
                media_type="image/png",
                filename=filename
            )
        else:
            # Return image as base64
            import base64
            with open(image_path, "rb") as image_file:
                image_data = base64.b64encode(image_file.read()).decode()
            
            return JSONResponse({
                "job_id": job_id,
                "image_index": 0,
                "image_data": f"data:image/png;base64,{image_data}",
                "image_url": f"/static/{os.path.basename(image_path)}",
                "thumbnail_path": f"/static/thumbnails/{os.path.basename(image_path)}"
            })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting test result image: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

async def _calculate_wait_time(priority: str = "normal") -> int:
    """Calculate estimated wait time based on queue status and priority"""
    try:
        queue_length = len(queue)
        if queue_length == 0:
            return 0
        
        # Base calculation: assume 1 minute per job
        base_wait = queue_length * 60
        
        # Adjust for priority
        if priority == "high":
            base_wait = int(base_wait * 0.5)  # Premium users get 50% faster processing
        
        return min(base_wait, 600)  # Cap at 10 minutes
    except Exception:
        return 300  # Default 5 minutes if calculation fails

async def _get_queue_position(job_id: str) -> Optional[int]:
    """Get the position of a job in the queue"""
    try:
        job_ids = queue.job_ids
        if job_id in job_ids:
            return job_ids.index(job_id) + 1
        return None
    except Exception:
        return None

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info"
    )