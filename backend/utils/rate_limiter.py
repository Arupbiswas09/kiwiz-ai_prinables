"""
Rate limiter for controlling concurrent requests and preventing GPU overuse
"""

import time
from typing import Optional
import redis
from .logger import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """Redis-based rate limiter with concurrent job tracking"""
    
    def __init__(self, redis_client: redis.Redis, max_requests: int = 6, window: int = 3600):
        self.redis = redis_client
        self.max_requests = max_requests
        self.window = window
        self.concurrent_key = "kiwiz:concurrent_jobs"
        self.rate_limit_key = "kiwiz:rate_limit"
    
    async def allow_request(self, user_id: Optional[str] = None) -> bool:
        """
        Check if request is allowed based on concurrent jobs and rate limits
        """
        try:
            # Check concurrent jobs limit
            current_jobs = self.redis.get(self.concurrent_key)
            current_jobs = int(current_jobs) if current_jobs else 0
            
            if current_jobs >= self.max_requests:
                logger.warning(f"Concurrent jobs limit reached: {current_jobs}/{self.max_requests}")
                return False
            
            # Check rate limit per user (if user_id provided)
            if user_id:
                user_key = f"{self.rate_limit_key}:{user_id}"
                current_time = int(time.time())
                window_start = current_time - self.window
                
                # Remove old entries
                self.redis.zremrangebyscore(user_key, 0, window_start)
                
                # Count requests in current window
                request_count = self.redis.zcard(user_key)
                
                # Check if user has exceeded rate limit (50 requests per hour for freemium)
                user_limit = 50
                if request_count >= user_limit:
                    logger.warning(f"Rate limit exceeded for user {user_id}: {request_count}/{user_limit}")
                    return False
                
                # Add current request
                self.redis.zadd(user_key, {str(current_time): current_time})
                self.redis.expire(user_key, self.window)
            
            # Increment concurrent jobs counter
            self.redis.incr(self.concurrent_key)
            self.redis.expire(self.concurrent_key, 3600)  # Expire after 1 hour as safety
            
            return True
            
        except Exception as e:
            logger.error(f"Rate limiter error: {e}")
            # In case of Redis error, allow request but log the issue
            return True
    
    def release_request(self):
        """Release a concurrent job slot"""
        try:
            current_jobs = self.redis.get(self.concurrent_key)
            if current_jobs and int(current_jobs) > 0:
                self.redis.decr(self.concurrent_key)
        except Exception as e:
            logger.error(f"Error releasing request: {e}")
    
    def get_current_load(self) -> dict:
        """Get current system load information"""
        try:
            current_jobs = self.redis.get(self.concurrent_key)
            current_jobs = int(current_jobs) if current_jobs else 0
            
            return {
                "current_jobs": current_jobs,
                "max_jobs": self.max_requests,
                "load_percentage": (current_jobs / self.max_requests) * 100
            }
        except Exception as e:
            logger.error(f"Error getting current load: {e}")
            return {
                "current_jobs": 0,
                "max_jobs": self.max_requests,
                "load_percentage": 0
            }
    
    def get_user_usage(self, user_id: str) -> dict:
        """Get user's current usage statistics"""
        try:
            user_key = f"{self.rate_limit_key}:{user_id}"
            current_time = int(time.time())
            window_start = current_time - self.window
            
            # Remove old entries
            self.redis.zremrangebyscore(user_key, 0, window_start)
            
            # Count requests in current window
            request_count = self.redis.zcard(user_key)
            
            return {
                "requests_used": request_count,
                "requests_limit": 50,  # Freemium limit
                "window_hours": self.window // 3600,
                "reset_time": current_time + self.window
            }
        except Exception as e:
            logger.error(f"Error getting user usage: {e}")
            return {
                "requests_used": 0,
                "requests_limit": 50,
                "window_hours": 1,
                "reset_time": int(time.time()) + 3600
            }