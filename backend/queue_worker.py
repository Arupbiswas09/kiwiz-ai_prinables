"""
Background worker for image generation tasks using RQ (Redis Queue)
"""

import os
import asyncio
import uuid
from datetime import datetime
from typing import Dict, Any, Optional

import redis
from rq import Worker, Queue, Connection
from rq.job import Job

from models.schemas import ComfyUIRequest, ImageResult
from ws_client import ComfyUIClient
from utils.config import settings
from utils.logger import setup_logger, get_logger
from utils.rate_limiter import RateLimiter

# Setup logging for worker
logger = setup_logger(__name__)

# Redis connection
redis_client = redis.Redis.from_url(settings.REDIS_URL)
rate_limiter = RateLimiter(redis_client, settings.MAX_CONCURRENT_JOBS)


def generate_image_task(
    prompt: str, 
    generation_type: str, 
    batch_size: int = 1,
    style_preferences: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = None,
    priority: str = "normal"
) -> Dict[str, Any]:
    """
    Background task for generating images using ComfyUI
    
    Args:
        prompt: Text prompt for image generation
        generation_type: Type of generation (coloring, tracing, drawing)
        batch_size: Number of images to generate (1-10)
        style_preferences: Optional style preferences
        user_id: User ID for tracking and notifications
        priority: Job priority (normal, high)
        
    Returns:
        Dictionary containing generation results
    """
    job = Job.fetch(id=Job.get_current().id, connection=redis_client)
    job_id = job.id
    
    # Update job metadata
    job.meta.update({
        "batch_size": batch_size,
        "user_id": user_id,
        "priority": priority,
        "progress": 0,
        "completed_images": 0
    })
    job.save_meta()
    
    logger.info(f"Starting image generation job {job_id}: {generation_type} - batch:{batch_size} - user:{user_id}")
    
    try:
        # Run async generation
        result = asyncio.run(_generate_batch_async(
            prompt, generation_type, batch_size, style_preferences, user_id, job_id
        ))
        
        if result:
            logger.info(f"Job {job_id} completed successfully - {len(result.get('image_paths', []))} images")
            return result
        else:
            logger.error(f"Job {job_id} failed - no result returned")
            raise Exception("Image generation failed")
            
    except Exception as e:
        logger.error(f"Job {job_id} failed with error: {str(e)}")
        raise
    finally:
        # Release the concurrent job slot
        rate_limiter.release_request()


async def _generate_batch_async(
    prompt: str,
    generation_type: str,
    batch_size: int,
    style_preferences: Optional[Dict[str, Any]],
    user_id: Optional[str],
    job_id: str
) -> Optional[Dict[str, Any]]:
    """
    Generate a batch of images asynchronously
    """
    try:
        # Import WebSocket manager for notifications
        from services.websocket_service import WebSocketManager
        websocket_manager = WebSocketManager(redis_client)
        
        image_paths = []
        job = Job.fetch(id=job_id, connection=redis_client)
        
        for i in range(batch_size):
            logger.info(f"Generating image {i+1}/{batch_size} for job {job_id}")
            
            # Update progress
            progress = int((i / batch_size) * 100)
            job.meta.update({
                "progress": progress,
                "completed_images": i
            })
            job.save_meta()
            
            # Send WebSocket update
            if user_id:
                await websocket_manager.send_job_update(user_id, {
                    "job_id": job_id,
                    "status": "processing",
                    "progress": progress,
                    "completed_images": i,
                    "batch_size": batch_size
                })
            
            # Create ComfyUI request for this image
            comfyui_request = ComfyUIRequest(
                prompt=prompt,
                generation_type=generation_type,
                workflow_id=str(uuid.uuid4()),
                batch_size=1  # Single image per request for better control
            )
            
            # Generate single image
            result = await _generate_single_image_async(comfyui_request, job_id, i)
            
            if result and result.get("image_path"):
                image_paths.append(result["image_path"])
            else:
                logger.warning(f"Failed to generate image {i+1} for job {job_id}")
        
        # Final progress update
        job.meta.update({
            "progress": 100,
            "completed_images": len(image_paths)
        })
        job.save_meta()
        
        # Send completion notification
        if user_id:
            await websocket_manager.send_job_update(user_id, {
                "job_id": job_id,
                "status": "completed",
                "progress": 100,
                "completed_images": len(image_paths),
                "batch_size": batch_size
            })
        
        if image_paths:
            return {
                "job_id": job_id,
                "image_paths": image_paths,
                "generation_type": generation_type,
                "prompt": prompt,
                "batch_size": batch_size,
                "completed_images": len(image_paths),
                "created_at": datetime.now().isoformat(),
                "user_id": user_id
            }
        
        return None
        
    except Exception as e:
        logger.error(f"Batch generation failed for job {job_id}: {e}")
        return None

async def _generate_single_image_async(request: ComfyUIRequest, job_id: str, image_index: int = 0) -> Optional[Dict[str, Any]]:
    """
    Generate a single image with retry logic
    """
    max_retries = settings.RETRY_ATTEMPTS
    retry_count = 0
    
    while retry_count < max_retries:
        try:
            async with ComfyUIClient() as client:
                result = await client.generate_image(request)
                
                if result:
                    # Save the image locally
                    image_path = await _save_image(
                        result["image_data"],
                        job_id,
                        request.generation_type,
                        result.get("filename", f"{job_id}_{image_index}.png"),
                        image_index
                    )
                    
                    if image_path:
                        return {
                            "job_id": job_id,
                            "image_path": image_path,
                            "image_index": image_index,
                            "generation_type": request.generation_type,
                            "prompt": request.prompt,
                            "created_at": datetime.now().isoformat(),
                            "comfyui_prompt_id": result.get("prompt_id"),
                            "original_filename": result.get("filename")
                        }
                
                logger.warning(f"Generation attempt {retry_count + 1} failed for job {job_id}, image {image_index}")
                retry_count += 1
                
                if retry_count < max_retries:
                    # Wait before retry
                    await asyncio.sleep(5 * retry_count)  # Exponential backoff
                
        except Exception as e:
            logger.error(f"Generation attempt {retry_count + 1} error for job {job_id}, image {image_index}: {e}")
            retry_count += 1
            
            if retry_count < max_retries:
                await asyncio.sleep(5 * retry_count)
    
    logger.error(f"All retry attempts failed for job {job_id}, image {image_index}")
    return None


async def _save_image(
    image_data: bytes, 
    job_id: str, 
    generation_type: str, 
    original_filename: str,
    image_index: int = 0
) -> Optional[str]:
    """
    Save generated image to local storage
    
    Args:
        image_data: Raw image data
        job_id: Job identifier
        generation_type: Type of generation
        original_filename: Original filename from ComfyUI
        image_index: Index for batch processing
        
    Returns:
        Path to saved image file
    """
    try:
        # Create filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"kiwiz_{generation_type}_{job_id}_{image_index}_{timestamp}.png"
        
        # Ensure output directory exists
        os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
        
        # Create thumbnails directory
        thumbnails_dir = os.path.join(settings.OUTPUT_DIR, "thumbnails")
        os.makedirs(thumbnails_dir, exist_ok=True)
        
        # Full path
        image_path = os.path.join(settings.OUTPUT_DIR, filename)
        
        # Save image
        with open(image_path, "wb") as f:
            f.write(image_data)
        
        # Create thumbnail
        await _create_thumbnail(image_path, thumbnails_dir, filename)
        
        # Verify file was saved
        if os.path.exists(image_path) and os.path.getsize(image_path) > 0:
            logger.info(f"Image saved successfully: {image_path}")
            return image_path
        else:
            logger.error(f"Failed to save image: {image_path}")
            return None
            
    except Exception as e:
        logger.error(f"Error saving image: {e}")
        return None

async def _create_thumbnail(image_path: str, thumbnails_dir: str, filename: str):
    """Create a thumbnail for the generated image"""
    try:
        from PIL import Image
        
        thumbnail_path = os.path.join(thumbnails_dir, filename)
        
        with Image.open(image_path) as img:
            # Create thumbnail (max 300x300)
            img.thumbnail((300, 300), Image.Resampling.LANCZOS)
            img.save(thumbnail_path, "PNG", optimize=True)
            
        logger.info(f"Thumbnail created: {thumbnail_path}")
        
    except Exception as e:
        logger.error(f"Error creating thumbnail: {e}")


def cleanup_old_images():
    """
    Cleanup old generated images to save disk space
    """
    try:
        import time
        
        current_time = time.time()
        max_age = 7 * 24 * 3600  # 7 days in seconds
        
        if not os.path.exists(settings.OUTPUT_DIR):
            return
        
        cleaned_count = 0
        for filename in os.listdir(settings.OUTPUT_DIR):
            file_path = os.path.join(settings.OUTPUT_DIR, filename)
            
            if os.path.isfile(file_path):
                file_age = current_time - os.path.getmtime(file_path)
                
                if file_age > max_age:
                    try:
                        os.remove(file_path)
                        cleaned_count += 1
                        logger.info(f"Cleaned up old image: {filename}")
                    except Exception as e:
                        logger.error(f"Error removing old image {filename}: {e}")
        
        if cleaned_count > 0:
            logger.info(f"Cleanup completed: {cleaned_count} old images removed")
            
    except Exception as e:
        logger.error(f"Error during cleanup: {e}")


def run_worker():
    """
    Run the RQ worker
    """
    logger.info("Starting Kiwiz image generation worker")
    
    # Cleanup old images on startup
    cleanup_old_images()
    
    # Create queue
    queue = Queue('image_generation', connection=redis_client)
    
    # Create worker
    worker = Worker(
        [queue],
        connection=redis_client,
        name=f"kiwiz-worker-{uuid.uuid4().hex[:8]}"
    )
    
    # Set up worker exception handler
    def handle_worker_exception(job, exc_type, exc_value, traceback):
        logger.error(f"Worker exception in job {job.id}: {exc_value}")
        # Release concurrent job slot on exception
        rate_limiter.release_request()
    
    worker.push_exc_handler(handle_worker_exception)
    
    try:
        # Start worker
        logger.info(f"Worker {worker.name} started, listening on queue: image_generation")
        worker.work(with_scheduler=True)
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user")
    except Exception as e:
        logger.error(f"Worker error: {e}")
    finally:
        logger.info("Worker shutting down")


if __name__ == "__main__":
    run_worker()