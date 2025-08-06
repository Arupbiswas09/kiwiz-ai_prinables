"""
WebSocket client for communicating with ComfyUI API
"""

import json
import uuid
import asyncio
import aiohttp
import websockets
from typing import Dict, Any, Optional
from urllib.parse import urljoin

from utils.config import settings
from utils.logger import get_logger
from models.schemas import ComfyUIRequest

logger = get_logger(__name__)


class ComfyUIClient:
    """WebSocket client for ComfyUI API communication"""
    
    def __init__(self):
        self.ws_url = settings.COMFYUI_WS_URL
        self.api_url = settings.COMFYUI_API_URL
        self.client_id = str(uuid.uuid4())
        self.session = None
        self.websocket = None
    
    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.websocket:
            await self.websocket.close()
        if self.session:
            await self.session.close()
    
    async def connect(self) -> bool:
        """Establish WebSocket connection to ComfyUI"""
        try:
            ws_url_with_client = f"{self.ws_url}?clientId={self.client_id}"
            self.websocket = await websockets.connect(
                ws_url_with_client,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10
            )
            logger.info(f"Connected to ComfyUI WebSocket: {self.client_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to ComfyUI WebSocket: {e}")
            return False
    
    async def disconnect(self):
        """Close WebSocket connection"""
        if self.websocket:
            await self.websocket.close()
            self.websocket = None
    
    async def queue_prompt(self, prompt_data: Dict[str, Any]) -> Optional[str]:
        """
        Queue a prompt for generation
        
        Args:
            prompt_data: The prompt workflow data
            
        Returns:
            Prompt ID if successful, None otherwise
        """
        try:
            queue_url = urljoin(self.api_url, "/prompt")
            
            payload = {
                "prompt": prompt_data,
                "client_id": self.client_id
            }
            
            async with self.session.post(queue_url, json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    prompt_id = result.get("prompt_id")
                    logger.info(f"Prompt queued successfully: {prompt_id}")
                    return prompt_id
                else:
                    error_text = await response.text()
                    logger.error(f"Failed to queue prompt: {response.status} - {error_text}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error queuing prompt: {e}")
            return None
    
    async def wait_for_completion(self, prompt_id: str, timeout: int = 300) -> Optional[Dict[str, Any]]:
        """
        Wait for prompt completion and return results
        
        Args:
            prompt_id: The prompt ID to wait for
            timeout: Maximum time to wait in seconds
            
        Returns:
            Generation results if successful, None otherwise
        """
        try:
            if not self.websocket:
                logger.error("WebSocket not connected")
                return None
            
            start_time = asyncio.get_event_loop().time()
            
            while True:
                # Check timeout
                if asyncio.get_event_loop().time() - start_time > timeout:
                    logger.error(f"Timeout waiting for prompt {prompt_id}")
                    return None
                
                try:
                    # Wait for message with timeout
                    message = await asyncio.wait_for(
                        self.websocket.recv(),
                        timeout=10.0
                    )
                    
                    data = json.loads(message)
                    message_type = data.get("type")
                    
                    if message_type == "executing":
                        executing_data = data.get("data", {})
                        if executing_data.get("node") is None and executing_data.get("prompt_id") == prompt_id:
                            # Execution finished
                            logger.info(f"Prompt {prompt_id} execution completed")
                            return await self.get_images(prompt_id)
                    
                    elif message_type == "execution_error":
                        error_data = data.get("data", {})
                        if error_data.get("prompt_id") == prompt_id:
                            logger.error(f"Execution error for prompt {prompt_id}: {error_data}")
                            return None
                    
                    elif message_type == "progress":
                        progress_data = data.get("data", {})
                        if progress_data.get("prompt_id") == prompt_id:
                            value = progress_data.get("value", 0)
                            max_value = progress_data.get("max", 100)
                            logger.info(f"Progress for {prompt_id}: {value}/{max_value}")
                
                except asyncio.TimeoutError:
                    # Continue waiting, just log periodically
                    logger.debug(f"Still waiting for prompt {prompt_id}...")
                    continue
                except websockets.exceptions.ConnectionClosed:
                    logger.error("WebSocket connection closed")
                    return None
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to decode WebSocket message: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error waiting for completion: {e}")
            return None
    
    async def get_images(self, prompt_id: str) -> Optional[Dict[str, Any]]:
        """
        Get generated images for a completed prompt
        
        Args:
            prompt_id: The prompt ID
            
        Returns:
            Dictionary containing image information
        """
        try:
            history_url = urljoin(self.api_url, f"/history/{prompt_id}")
            
            async with self.session.get(history_url) as response:
                if response.status == 200:
                    history = await response.json()
                    
                    if prompt_id in history:
                        outputs = history[prompt_id].get("outputs", {})
                        
                        # Find the SaveImage node output
                        for node_id, output in outputs.items():
                            if "images" in output:
                                images = output["images"]
                                if images:
                                    return {
                                        "prompt_id": prompt_id,
                                        "images": images,
                                        "node_id": node_id
                                    }
                    
                    logger.warning(f"No images found for prompt {prompt_id}")
                    return None
                else:
                    logger.error(f"Failed to get history: {response.status}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error getting images: {e}")
            return None
    
    async def download_image(self, filename: str, subfolder: str = "", folder_type: str = "output") -> Optional[bytes]:
        """
        Download generated image from ComfyUI
        
        Args:
            filename: Name of the image file
            subfolder: Subfolder path
            folder_type: Type of folder (output, input, temp)
            
        Returns:
            Image data as bytes
        """
        try:
            view_url = urljoin(self.api_url, "/view")
            params = {
                "filename": filename,
                "type": folder_type
            }
            if subfolder:
                params["subfolder"] = subfolder
            
            async with self.session.get(view_url, params=params) as response:
                if response.status == 200:
                    return await response.read()
                else:
                    logger.error(f"Failed to download image: {response.status}")
                    return None
                    
        except Exception as e:
            logger.error(f"Error downloading image: {e}")
            return None
    
    async def generate_image(self, request: ComfyUIRequest) -> Optional[Dict[str, Any]]:
        """
        Complete image generation workflow
        
        Args:
            request: ComfyUI request object
            
        Returns:
            Dictionary containing generation results
        """
        try:
            # Connect to WebSocket
            if not await self.connect():
                return None
            
            # Convert request to ComfyUI format
            prompt_data = request.to_comfyui_format()
            
            # Queue the prompt
            prompt_id = await self.queue_prompt(prompt_data["prompt"])
            if not prompt_id:
                return None
            
            # Wait for completion
            result = await self.wait_for_completion(prompt_id)
            if not result:
                return None
            
            # Download the generated image
            images = result.get("images", [])
            if not images:
                logger.error("No images in result")
                return None
            
            image_info = images[0]
            image_data = await self.download_image(
                image_info["filename"],
                image_info.get("subfolder", ""),
                image_info.get("type", "output")
            )
            
            if not image_data:
                return None
            
            return {
                "prompt_id": prompt_id,
                "image_data": image_data,
                "filename": image_info["filename"],
                "generation_type": request.generation_type,
                "prompt": request.prompt
            }
            
        except Exception as e:
            logger.error(f"Error in generate_image: {e}")
            return None
        finally:
            await self.disconnect()


async def test_comfyui_connection() -> bool:
    """Test connection to ComfyUI API"""
    try:
        async with ComfyUIClient() as client:
            return await client.connect()
    except Exception as e:
        logger.error(f"ComfyUI connection test failed: {e}")
        return False