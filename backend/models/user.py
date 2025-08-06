"""
User models for Kiwiz Backend
Handles user authentication, subscription, and profile management
"""

from datetime import datetime, timedelta
from typing import Optional, List
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, validator
from passlib.context import CryptContext
import jwt

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

class UserRole(str, Enum):
    """User roles"""
    FREE = "free"
    PREMIUM = "premium"
    ADMIN = "admin"

class SubscriptionStatus(str, Enum):
    """Subscription status"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    CANCELLED = "cancelled"
    EXPIRED = "expired"

class UserCreate(BaseModel):
    """User creation request"""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    age: Optional[int] = Field(None, ge=3, le=100)
    parent_email: Optional[EmailStr] = None
    
    @validator('password')
    def validate_password(cls, v):
        """Validate password strength"""
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters long')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        if not any(c.isalpha() for c in v):
            raise ValueError('Password must contain at least one letter')
        return v
    
    @validator('parent_email')
    def validate_parent_email(cls, v, values):
        """Require parent email for children under 13"""
        age = values.get('age')
        if age and age < 13 and not v:
            raise ValueError('Parent email is required for users under 13')
        return v

class UserLogin(BaseModel):
    """User login request"""
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    """User response model"""
    id: str
    email: EmailStr
    full_name: str
    role: UserRole
    subscription_status: SubscriptionStatus
    created_at: datetime
    last_login: Optional[datetime]
    is_active: bool
    generation_count: int = 0
    monthly_generation_limit: int = 10

class UserUpdate(BaseModel):
    """User update request"""
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    age: Optional[int] = Field(None, ge=3, le=100)
    parent_email: Optional[EmailStr] = None

class TokenResponse(BaseModel):
    """Authentication token response"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse

class PasswordReset(BaseModel):
    """Password reset request"""
    email: EmailStr

class PasswordResetConfirm(BaseModel):
    """Password reset confirmation"""
    token: str
    new_password: str = Field(..., min_length=8, max_length=100)
    
    @validator('new_password')
    def validate_password(cls, v):
        """Validate password strength"""
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters long')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        if not any(c.isalpha() for c in v):
            raise ValueError('Password must contain at least one letter')
        return v

class SubscriptionUpdate(BaseModel):
    """Subscription update request"""
    plan: str = Field(..., pattern="^(free|premium)$")
    payment_method_id: Optional[str] = None

class UserUsageStats(BaseModel):
    """User usage statistics"""
    user_id: str
    monthly_generations: int
    total_generations: int
    monthly_limit: int
    remaining_generations: int
    subscription_status: SubscriptionStatus
    priority_queue_access: bool

class User:
    """User utility class for password hashing and token generation"""
    
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password"""
        return pwd_context.hash(password)
    
    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password"""
        return pwd_context.verify(plain_password, hashed_password)
    
    @staticmethod
    def create_access_token(data: dict, secret_key: str, expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token"""
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(hours=24)
        
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, secret_key, algorithm="HS256")
        return encoded_jwt
    
    @staticmethod
    def verify_token(token: str, secret_key: str) -> Optional[dict]:
        """Verify JWT token"""
        try:
            payload = jwt.decode(token, secret_key, algorithms=["HS256"])
            return payload
        except jwt.PyJWTError:
            return None