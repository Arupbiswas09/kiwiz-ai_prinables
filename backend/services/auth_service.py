"""
Authentication Service for Kiwiz Backend
Handles user authentication, registration, and session management
"""

import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import redis
import json

from models.user import (
    User, UserCreate, UserLogin, UserResponse, UserUpdate,
    TokenResponse, PasswordReset, PasswordResetConfirm,
    SubscriptionUpdate, UserUsageStats, UserRole, SubscriptionStatus
)
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

class AuthService:
    """Authentication service for user management"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.users_key = "users"
        self.sessions_key = "sessions"
        self.usage_key = "user_usage"
        
    async def register_user(self, user_data: UserCreate) -> UserResponse:
        """Register a new user"""
        try:
            # Check if user already exists
            if await self._user_exists(user_data.email):
                raise ValueError("User with this email already exists")
            
            # Create user ID
            user_id = str(uuid.uuid4())
            
            # Hash password
            hashed_password = User.hash_password(user_data.password)
            
            # Determine user role and limits
            role = UserRole.FREE
            monthly_limit = 10  # Free tier limit
            
            # Create user record
            user_record = {
                "id": user_id,
                "email": user_data.email,
                "full_name": user_data.full_name,
                "age": user_data.age,
                "parent_email": user_data.parent_email,
                "password_hash": hashed_password,
                "role": role.value,
                "subscription_status": SubscriptionStatus.INACTIVE.value,
                "created_at": datetime.utcnow().isoformat(),
                "last_login": None,
                "is_active": True,
                "generation_count": 0,
                "monthly_generation_limit": monthly_limit
            }
            
            # Store user in Redis
            await self._store_user(user_id, user_record)
            
            # Initialize usage tracking
            await self._init_user_usage(user_id)
            
            logger.info(f"User registered successfully: {user_data.email}")
            
            return UserResponse(
                id=user_id,
                email=user_data.email,
                full_name=user_data.full_name,
                role=role,
                subscription_status=SubscriptionStatus.INACTIVE,
                created_at=datetime.fromisoformat(user_record["created_at"]),
                last_login=None,
                is_active=True,
                generation_count=0,
                monthly_generation_limit=monthly_limit
            )
            
        except Exception as e:
            logger.error(f"Error registering user: {str(e)}")
            raise
    
    async def authenticate_user(self, login_data: UserLogin) -> TokenResponse:
        """Authenticate user and return token"""
        try:
            # Find user by email
            user_record = await self._get_user_by_email(login_data.email)
            if not user_record:
                raise ValueError("Invalid email or password")
            
            # Verify password
            if not User.verify_password(login_data.password, user_record["password_hash"]):
                raise ValueError("Invalid email or password")
            
            # Check if user is active
            if not user_record.get("is_active", True):
                raise ValueError("Account is deactivated")
            
            # Update last login
            user_record["last_login"] = datetime.utcnow().isoformat()
            await self._store_user(user_record["id"], user_record)
            
            # Create access token
            token_data = {
                "user_id": user_record["id"],
                "email": user_record["email"],
                "role": user_record["role"]
            }
            
            expires_delta = timedelta(hours=24)
            access_token = User.create_access_token(
                token_data, 
                settings.SECRET_KEY, 
                expires_delta
            )
            
            # Store session
            await self._store_session(user_record["id"], access_token)
            
            # Create user response
            user_response = UserResponse(
                id=user_record["id"],
                email=user_record["email"],
                full_name=user_record["full_name"],
                role=UserRole(user_record["role"]),
                subscription_status=SubscriptionStatus(user_record["subscription_status"]),
                created_at=datetime.fromisoformat(user_record["created_at"]),
                last_login=datetime.fromisoformat(user_record["last_login"]),
                is_active=user_record["is_active"],
                generation_count=user_record.get("generation_count", 0),
                monthly_generation_limit=user_record.get("monthly_generation_limit", 10)
            )
            
            logger.info(f"User authenticated successfully: {login_data.email}")
            
            return TokenResponse(
                access_token=access_token,
                token_type="bearer",
                expires_in=int(expires_delta.total_seconds()),
                user=user_response
            )
            
        except Exception as e:
            logger.error(f"Error authenticating user: {str(e)}")
            raise
    
    async def get_current_user(self, token: str) -> Optional[UserResponse]:
        """Get current user from token"""
        try:
            # Verify token
            payload = User.verify_token(token, settings.SECRET_KEY)
            if not payload:
                return None
            
            user_id = payload.get("user_id")
            if not user_id:
                return None
            
            # Check if session exists
            if not await self._session_exists(user_id, token):
                return None
            
            # Get user record
            user_record = await self._get_user_by_id(user_id)
            if not user_record or not user_record.get("is_active", True):
                return None
            
            return UserResponse(
                id=user_record["id"],
                email=user_record["email"],
                full_name=user_record["full_name"],
                role=UserRole(user_record["role"]),
                subscription_status=SubscriptionStatus(user_record["subscription_status"]),
                created_at=datetime.fromisoformat(user_record["created_at"]),
                last_login=datetime.fromisoformat(user_record["last_login"]) if user_record.get("last_login") else None,
                is_active=user_record["is_active"],
                generation_count=user_record.get("generation_count", 0),
                monthly_generation_limit=user_record.get("monthly_generation_limit", 10)
            )
            
        except Exception as e:
            logger.error(f"Error getting current user: {str(e)}")
            return None
    
    async def update_user(self, user_id: str, update_data: UserUpdate) -> UserResponse:
        """Update user profile"""
        try:
            user_record = await self._get_user_by_id(user_id)
            if not user_record:
                raise ValueError("User not found")
            
            # Update fields
            if update_data.full_name:
                user_record["full_name"] = update_data.full_name
            if update_data.age is not None:
                user_record["age"] = update_data.age
            if update_data.parent_email:
                user_record["parent_email"] = update_data.parent_email
            
            # Store updated user
            await self._store_user(user_id, user_record)
            
            logger.info(f"User updated successfully: {user_id}")
            
            return UserResponse(
                id=user_record["id"],
                email=user_record["email"],
                full_name=user_record["full_name"],
                role=UserRole(user_record["role"]),
                subscription_status=SubscriptionStatus(user_record["subscription_status"]),
                created_at=datetime.fromisoformat(user_record["created_at"]),
                last_login=datetime.fromisoformat(user_record["last_login"]) if user_record.get("last_login") else None,
                is_active=user_record["is_active"],
                generation_count=user_record.get("generation_count", 0),
                monthly_generation_limit=user_record.get("monthly_generation_limit", 10)
            )
            
        except Exception as e:
            logger.error(f"Error updating user: {str(e)}")
            raise
    
    async def get_user_usage(self, user_id: str) -> UserUsageStats:
        """Get user usage statistics"""
        try:
            user_record = await self._get_user_by_id(user_id)
            if not user_record:
                raise ValueError("User not found")
            
            # Get usage data from Redis
            usage_data = await self._get_user_usage_data(user_id)
            
            monthly_generations = usage_data.get("monthly_generations", 0)
            total_generations = usage_data.get("total_generations", 0)
            monthly_limit = user_record.get("monthly_generation_limit", 10)
            
            return UserUsageStats(
                user_id=user_id,
                monthly_generations=monthly_generations,
                total_generations=total_generations,
                monthly_limit=monthly_limit,
                remaining_generations=max(0, monthly_limit - monthly_generations),
                subscription_status=SubscriptionStatus(user_record["subscription_status"]),
                priority_queue_access=user_record["role"] in [UserRole.PREMIUM.value, UserRole.ADMIN.value]
            )
            
        except Exception as e:
            logger.error(f"Error getting user usage: {str(e)}")
            raise
    
    async def increment_usage(self, user_id: str, count: int = 1) -> None:
        """Increment user generation count"""
        try:
            # Update monthly and total counts
            current_month = datetime.utcnow().strftime("%Y-%m")
            usage_key = f"{self.usage_key}:{user_id}"
            
            # Use Redis pipeline for atomic operations
            pipe = self.redis.pipeline()
            pipe.hincrby(usage_key, "total_generations", count)
            pipe.hincrby(usage_key, f"monthly_{current_month}", count)
            pipe.hset(usage_key, "last_updated", datetime.utcnow().isoformat())
            pipe.expire(usage_key, 86400 * 365)  # Expire after 1 year
            await pipe.execute()
            
            logger.info(f"Usage incremented for user {user_id}: +{count}")
            
        except Exception as e:
            logger.error(f"Error incrementing usage: {str(e)}")
            raise
    
    async def logout_user(self, user_id: str, token: str) -> None:
        """Logout user by removing session"""
        try:
            await self._remove_session(user_id, token)
            logger.info(f"User logged out: {user_id}")
        except Exception as e:
            logger.error(f"Error logging out user: {str(e)}")
            raise
    
    # Private helper methods
    async def _user_exists(self, email: str) -> bool:
        """Check if user exists by email"""
        users = await self._get_all_users()
        return any(user.get("email") == email for user in users.values())
    
    async def _get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Get user by email"""
        users = await self._get_all_users()
        for user in users.values():
            if user.get("email") == email:
                return user
        return None
    
    async def _get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get user by ID"""
        user_data = self.redis.hget(self.users_key, user_id)
        if user_data:
            return json.loads(user_data)
        return None
    
    async def _store_user(self, user_id: str, user_record: Dict[str, Any]) -> None:
        """Store user record in Redis"""
        self.redis.hset(self.users_key, user_id, json.dumps(user_record))
    
    async def _get_all_users(self) -> Dict[str, Dict[str, Any]]:
        """Get all users"""
        users_data = self.redis.hgetall(self.users_key)
        return {k.decode(): json.loads(v) for k, v in users_data.items()}
    
    async def _store_session(self, user_id: str, token: str) -> None:
        """Store user session"""
        session_key = f"{self.sessions_key}:{user_id}"
        self.redis.sadd(session_key, token)
        self.redis.expire(session_key, 86400)  # 24 hours
    
    async def _session_exists(self, user_id: str, token: str) -> bool:
        """Check if session exists"""
        session_key = f"{self.sessions_key}:{user_id}"
        return self.redis.sismember(session_key, token)
    
    async def _remove_session(self, user_id: str, token: str) -> None:
        """Remove user session"""
        session_key = f"{self.sessions_key}:{user_id}"
        self.redis.srem(session_key, token)
    
    async def _init_user_usage(self, user_id: str) -> None:
        """Initialize user usage tracking"""
        usage_key = f"{self.usage_key}:{user_id}"
        current_month = datetime.utcnow().strftime("%Y-%m")
        
        usage_data = {
            "total_generations": 0,
            f"monthly_{current_month}": 0,
            "created_at": datetime.utcnow().isoformat(),
            "last_updated": datetime.utcnow().isoformat()
        }
        
        self.redis.hmset(usage_key, usage_data)
        self.redis.expire(usage_key, 86400 * 365)  # Expire after 1 year
    
    async def _get_user_usage_data(self, user_id: str) -> Dict[str, Any]:
        """Get user usage data"""
        usage_key = f"{self.usage_key}:{user_id}"
        usage_data = self.redis.hgetall(usage_key)
        
        if not usage_data:
            await self._init_user_usage(user_id)
            usage_data = self.redis.hgetall(usage_key)
        
        # Convert bytes to strings and get current month data
        result = {k.decode(): v.decode() for k, v in usage_data.items()}
        current_month = datetime.utcnow().strftime("%Y-%m")
        
        return {
            "total_generations": int(result.get("total_generations", 0)),
            "monthly_generations": int(result.get(f"monthly_{current_month}", 0)),
            "last_updated": result.get("last_updated")
        }