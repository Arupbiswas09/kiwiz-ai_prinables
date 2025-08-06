"""
Mock ComfyUI server for testing purposes
This simulates the ComfyUI API endpoints for development and testing
"""

import asyncio
import json
import uuid
import time
from datetime import datetime
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from typing import Dict, Any
import uvicorn

app = FastAPI(title="Mock ComfyUI Server")

# Store active jobs
active_jobs: Dict[str, Dict[str, Any]] = {}

@app.get("/")
async def root():
    return {"message": "Mock ComfyUI Server"}

@app.post("/prompt")
async def queue_prompt(request: Dict[str, Any]):
    """Mock prompt queuing endpoint"""
    prompt_id = str(uuid.uuid4())
    
    # Store the job
    active_jobs[prompt_id] = {
        "prompt_id": prompt_id,
        "status": "queued",
        "created_at": datetime.now().isoformat(),
        "workflow": request.get("prompt", {}),
        "client_id": request.get("client_id")
    }
    
    # Simulate processing
    asyncio.create_task(simulate_processing(prompt_id))
    
    return {
        "prompt_id": prompt_id,
        "number": len(active_jobs),
        "node_errors": {}
    }

@app.get("/history/{prompt_id}")
async def get_history(prompt_id: str):
    """Mock history endpoint"""
    if prompt_id not in active_jobs:
        return {}
    
    job = active_jobs[prompt_id]
    
    if job["status"] == "completed":
        return {
            prompt_id: {
                "prompt": job["workflow"],
                "outputs": {
                    "9": {
                        "images": [
                            {
                                "filename": f"mock_image_{prompt_id}.png",
                                "subfolder": "",
                                "type": "output"
                            }
                        ]
                    }
                }
            }
        }
    else:
        return {}

@app.get("/view")
async def view_image():
    """Mock image viewing endpoint"""
    # Return a simple 1x1 pixel PNG
    import base64
    
    # 1x1 white pixel PNG
    png_data = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
    )
    
    from fastapi.responses import Response
    return Response(content=png_data, media_type="image/png")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, client_id: str = None):
    """Mock WebSocket endpoint"""
    await websocket.accept()
    
    try:
        while True:
            # Wait for messages
            data = await websocket.receive_text()
            message = json.loads(data)
            
            # Echo back a simple response
            await websocket.send_text(json.dumps({
                "type": "status",
                "data": {"status": {"exec_info": {"queue_remaining": 0}}}
            }))
            
    except WebSocketDisconnect:
        pass

async def simulate_processing(prompt_id: str):
    """Simulate image processing"""
    await asyncio.sleep(2)  # Simulate 2 seconds of processing
    
    if prompt_id in active_jobs:
        active_jobs[prompt_id]["status"] = "completed"

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8188)