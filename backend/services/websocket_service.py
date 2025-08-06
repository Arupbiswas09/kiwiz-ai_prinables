"""
WebSocket Service for Kiwiz Backend
Handles real-time communication for queue updates and job status
"""

import json
import asyncio
from typing import Dict, Set, Optional, Any
from datetime import datetime
import redis

from fastapi import WebSocket, WebSocketDisconnect
from models.schemas import WebSocketMessage, QueueUpdate, SystemStats
from utils.logger import get_logger

logger = get_logger(__name__)

class WebSocketManager:
    """WebSocket connection manager for real-time updates"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.active_connections: Dict[str, WebSocket] = {}
        self.user_connections: Dict[str, Set[str]] = {}  # user_id -> set of connection_ids
        self.connection_users: Dict[str, str] = {}  # connection_id -> user_id
        
    async def connect(self, websocket: WebSocket, connection_id: str, user_id: Optional[str] = None) -> None:
        """Accept WebSocket connection"""
        try:
            await websocket.accept()
            self.active_connections[connection_id] = websocket
            
            if user_id:
                self.connection_users[connection_id] = user_id
                if user_id not in self.user_connections:
                    self.user_connections[user_id] = set()
                self.user_connections[user_id].add(connection_id)
            
            logger.info(f"WebSocket connected: {connection_id} (user: {user_id})")
            
            # Send initial system stats
            await self.send_system_stats(connection_id)
            
        except Exception as e:
            logger.error(f"Error connecting WebSocket: {str(e)}")
            raise
    
    async def disconnect(self, connection_id: str) -> None:
        """Remove WebSocket connection"""
        try:
            if connection_id in self.active_connections:
                del self.active_connections[connection_id]
            
            if connection_id in self.connection_users:
                user_id = self.connection_users[connection_id]
                del self.connection_users[connection_id]
                
                if user_id in self.user_connections:
                    self.user_connections[user_id].discard(connection_id)
                    if not self.user_connections[user_id]:
                        del self.user_connections[user_id]
            
            logger.info(f"WebSocket disconnected: {connection_id}")
            
        except Exception as e:
            logger.error(f"Error disconnecting WebSocket: {str(e)}")
    
    async def send_personal_message(self, message: dict, connection_id: str) -> None:
        """Send message to specific connection"""
        try:
            if connection_id in self.active_connections:
                websocket = self.active_connections[connection_id]
                await websocket.send_text(json.dumps(message))
        except WebSocketDisconnect:
            await self.disconnect(connection_id)
        except Exception as e:
            logger.error(f"Error sending personal message: {str(e)}")
    
    async def send_user_message(self, message: dict, user_id: str) -> None:
        """Send message to all connections of a specific user"""
        try:
            if user_id in self.user_connections:
                disconnected_connections = []
                
                for connection_id in self.user_connections[user_id].copy():
                    try:
                        if connection_id in self.active_connections:
                            websocket = self.active_connections[connection_id]
                            await websocket.send_text(json.dumps(message))
                    except WebSocketDisconnect:
                        disconnected_connections.append(connection_id)
                    except Exception as e:
                        logger.error(f"Error sending user message to {connection_id}: {str(e)}")
                        disconnected_connections.append(connection_id)
                
                # Clean up disconnected connections
                for connection_id in disconnected_connections:
                    await self.disconnect(connection_id)
                    
        except Exception as e:
            logger.error(f"Error sending user message: {str(e)}")
    
    async def broadcast(self, message: dict) -> None:
        """Broadcast message to all connected clients"""
        try:
            disconnected_connections = []
            
            for connection_id, websocket in self.active_connections.items():
                try:
                    await websocket.send_text(json.dumps(message))
                except WebSocketDisconnect:
                    disconnected_connections.append(connection_id)
                except Exception as e:
                    logger.error(f"Error broadcasting to {connection_id}: {str(e)}")
                    disconnected_connections.append(connection_id)
            
            # Clean up disconnected connections
            for connection_id in disconnected_connections:
                await self.disconnect(connection_id)
                
        except Exception as e:
            logger.error(f"Error broadcasting message: {str(e)}")
    
    async def send_job_update(self, job_id: str, status: str, user_id: str, 
                            progress: Optional[int] = None, 
                            result_urls: Optional[list] = None,
                            error_message: Optional[str] = None) -> None:
        """Send job status update to user"""
        try:
            message = WebSocketMessage(
                type="job_update",
                data={
                    "job_id": job_id,
                    "status": status,
                    "progress": progress,
                    "result_urls": result_urls,
                    "error_message": error_message,
                    "timestamp": datetime.utcnow().isoformat()
                },
                user_id=user_id
            ).dict()
            
            await self.send_user_message(message, user_id)
            
        except Exception as e:
            logger.error(f"Error sending job update: {str(e)}")
    
    async def send_queue_update(self, queue_stats: QueueUpdate, user_id: Optional[str] = None) -> None:
        """Send queue status update"""
        try:
            message = WebSocketMessage(
                type="queue_update",
                data=queue_stats.dict(),
                user_id=user_id
            ).dict()
            
            if user_id:
                await self.send_user_message(message, user_id)
            else:
                await self.broadcast(message)
                
        except Exception as e:
            logger.error(f"Error sending queue update: {str(e)}")
    
    async def send_system_stats(self, connection_id: Optional[str] = None) -> None:
        """Send system statistics"""
        try:
            # Get current system stats
            stats = await self._get_system_stats()
            
            message = WebSocketMessage(
                type="system_stats",
                data=stats.dict()
            ).dict()
            
            if connection_id:
                await self.send_personal_message(message, connection_id)
            else:
                await self.broadcast(message)
                
        except Exception as e:
            logger.error(f"Error sending system stats: {str(e)}")
    
    async def send_notification(self, title: str, message: str, 
                              user_id: Optional[str] = None,
                              notification_type: str = "info") -> None:
        """Send notification to user or broadcast"""
        try:
            notification_message = WebSocketMessage(
                type="notification",
                data={
                    "title": title,
                    "message": message,
                    "type": notification_type,
                    "timestamp": datetime.utcnow().isoformat()
                },
                user_id=user_id
            ).dict()
            
            if user_id:
                await self.send_user_message(notification_message, user_id)
            else:
                await self.broadcast(notification_message)
                
        except Exception as e:
            logger.error(f"Error sending notification: {str(e)}")
    
    async def get_connection_count(self) -> int:
        """Get total number of active connections"""
        return len(self.active_connections)
    
    async def get_user_connection_count(self, user_id: str) -> int:
        """Get number of connections for a specific user"""
        return len(self.user_connections.get(user_id, set()))
    
    async def _get_system_stats(self) -> SystemStats:
        """Get current system statistics"""
        try:
            # Get queue stats from Redis
            queue_data = self.redis.hgetall("queue_stats")
            
            active_users = len(self.user_connections)
            total_generations_today = int(queue_data.get(b"total_generations_today", 0))
            average_generation_time = float(queue_data.get(b"average_generation_time", 60.0))
            
            # Determine queue health
            queue_size = int(queue_data.get(b"queue_size", 0))
            if queue_size < 5:
                queue_health = "healthy"
            elif queue_size < 15:
                queue_health = "degraded"
            else:
                queue_health = "critical"
            
            return SystemStats(
                active_users=active_users,
                total_generations_today=total_generations_today,
                average_generation_time=average_generation_time,
                queue_health=queue_health,
                gpu_utilization=None  # Would be populated from GPU monitoring
            )
            
        except Exception as e:
            logger.error(f"Error getting system stats: {str(e)}")
            return SystemStats(
                active_users=0,
                total_generations_today=0,
                average_generation_time=60.0,
                queue_health="unknown"
            )
    
    async def start_periodic_updates(self) -> None:
        """Start periodic system updates"""
        try:
            while True:
                await asyncio.sleep(30)  # Update every 30 seconds
                if self.active_connections:
                    await self.send_system_stats()
        except Exception as e:
            logger.error(f"Error in periodic updates: {str(e)}")
    
    async def cleanup_inactive_connections(self) -> None:
        """Clean up inactive connections"""
        try:
            inactive_connections = []
            
            for connection_id, websocket in self.active_connections.items():
                try:
                    # Send ping to check if connection is alive
                    await websocket.ping()
                except:
                    inactive_connections.append(connection_id)
            
            for connection_id in inactive_connections:
                await self.disconnect(connection_id)
                
            if inactive_connections:
                logger.info(f"Cleaned up {len(inactive_connections)} inactive connections")
                
        except Exception as e:
            logger.error(f"Error cleaning up connections: {str(e)}")

# Global WebSocket manager instance
websocket_manager = None

def get_websocket_manager(redis_client: redis.Redis) -> WebSocketManager:
    """Get or create WebSocket manager instance"""
    global websocket_manager
    if websocket_manager is None:
        websocket_manager = WebSocketManager(redis_client)
    return websocket_manager