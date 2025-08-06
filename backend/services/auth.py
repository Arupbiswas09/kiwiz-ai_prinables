"""
Authentication service for Kiwiz Backend
"""

import os
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from passlib.context import CryptContext
import jwt
from email_validator import validate_email, EmailNotValidError

from database import get_db, UserDB, PasswordResetTokenDB
from models.user import UserCreate, UserLogin, UserResponse, TokenResponse, PasswordReset, PasswordResetConfirm
from utils.config import settings

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT settings
SECRET_KEY = getattr(settings, 'SECRET_KEY', 'your-secret-key-change-in-production')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Security scheme
security = HTTPBearer()

class AuthService:
    """Authentication service"""
    
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password"""
        return pwd_context.hash(password)
    
    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password"""
        return pwd_context.verify(plain_password, hashed_password)
    
    @staticmethod
    def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token"""
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    
    @staticmethod
    def verify_token(token: str) -> Dict[str, Any]:
        """Verify JWT token"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired"
            )
        except jwt.JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
    
    @staticmethod
    def validate_email_format(email: str) -> bool:
        """Validate email format"""
        try:
            validate_email(email)
            return True
        except EmailNotValidError:
            return False
    
    @staticmethod
    def register_user(user_data: UserCreate, db: Session) -> UserResponse:
        """Register a new user"""
        # Validate email format
        if not AuthService.validate_email_format(user_data.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email format"
            )
        
        # Check if user already exists
        existing_user = db.query(UserDB).filter(UserDB.email == user_data.email).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        # Validate parent email if user is under 13
        if user_data.age and user_data.age < 13:
            if not user_data.parent_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Parent email is required for users under 13"
                )
            if not AuthService.validate_email_format(user_data.parent_email):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid parent email format"
                )
        
        # Create new user
        hashed_password = AuthService.hash_password(user_data.password)
        db_user = UserDB(
            email=user_data.email,
            hashed_password=hashed_password,
            full_name=user_data.full_name,
            age=user_data.age,
            parent_email=user_data.parent_email
        )
        
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        
        return UserResponse(
            id=db_user.id,
            email=db_user.email,
            full_name=db_user.full_name,
            age=db_user.age,
            parent_email=db_user.parent_email,
            role=db_user.role,
            subscription_status=db_user.subscription_status,
            is_active=db_user.is_active,
            generation_count=db_user.generation_count,
            monthly_generation_limit=db_user.monthly_generation_limit,
            created_at=db_user.created_at,
            last_login=db_user.last_login
        )
    
    @staticmethod
    def authenticate_user(login_data: UserLogin, db: Session) -> TokenResponse:
        """Authenticate user and return token"""
        user = db.query(UserDB).filter(UserDB.email == login_data.email).first()
        
        if not user or not AuthService.verify_password(login_data.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password"
            )
        
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is deactivated"
            )
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.commit()
        
        # Create access token
        access_token = AuthService.create_access_token(
            data={"sub": user.email, "user_id": user.id, "role": user.role}
        )
        
        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                age=user.age,
                parent_email=user.parent_email,
                role=user.role,
                subscription_status=user.subscription_status,
                is_active=user.is_active,
                generation_count=user.generation_count,
                monthly_generation_limit=user.monthly_generation_limit,
                created_at=user.created_at,
                last_login=user.last_login
            )
        )
    
    @staticmethod
    def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)) -> UserDB:
        """Get current authenticated user"""
        token = credentials.credentials
        payload = AuthService.verify_token(token)
        
        email = payload.get("sub")
        if email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        user = db.query(UserDB).filter(UserDB.email == email).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        return user
    
    @staticmethod
    def require_role(required_role: str):
        """Decorator to require specific role"""
        def role_checker(current_user: UserDB = Depends(AuthService.get_current_user)):
            if current_user.role != required_role and current_user.role != "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions"
                )
            return current_user
        return role_checker
    
    @staticmethod
    def create_password_reset_token(email: str, db: Session) -> str:
        """Create password reset token"""
        user = db.query(UserDB).filter(UserDB.email == email).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Generate secure token
        token = secrets.token_urlsafe(32)
        expires_at = datetime.utcnow() + timedelta(hours=1)  # Token expires in 1 hour
        
        # Save token to database
        reset_token = PasswordResetTokenDB(
            user_id=user.id,
            token=token,
            expires_at=expires_at
        )
        
        db.add(reset_token)
        db.commit()
        
        return token
    
    @staticmethod
    def reset_password(reset_data: PasswordResetConfirm, db: Session) -> bool:
        """Reset user password"""
        # Find valid token
        reset_token = db.query(PasswordResetTokenDB).filter(
            PasswordResetTokenDB.token == reset_data.token,
            PasswordResetTokenDB.used == False,
            PasswordResetTokenDB.expires_at > datetime.utcnow()
        ).first()
        
        if not reset_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )
        
        # Get user
        user = db.query(UserDB).filter(UserDB.id == reset_token.user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Update password
        user.hashed_password = AuthService.hash_password(reset_data.new_password)
        
        # Mark token as used
        reset_token.used = True
        
        db.commit()
        return True
    
    @staticmethod
    def check_generation_limit(user: UserDB) -> bool:
        """Check if user can generate more images"""
        if user.role == "admin":
            return True
        
        return user.generation_count < user.monthly_generation_limit
    
    @staticmethod
    def increment_generation_count(user: UserDB, db: Session, count: int = 1):
        """Increment user's generation count"""
        user.generation_count += count
        db.commit()

# Dependency functions
def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)) -> UserDB:
    """Get current authenticated user dependency"""
    return AuthService.get_current_user(credentials, db)

def get_current_active_user(current_user: UserDB = Depends(get_current_user)) -> UserDB:
    """Get current active user dependency"""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user

def require_admin(current_user: UserDB = Depends(get_current_user)) -> UserDB:
    """Require admin role dependency"""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user

def require_premium(current_user: UserDB = Depends(get_current_user)) -> UserDB:
    """Require premium subscription dependency"""
    if current_user.role not in ["premium", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Premium subscription required"
        )
    return current_user

def get_current_user_optional(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security), db: Session = Depends(get_db)) -> Optional[UserDB]:
    """Get current user if authenticated, otherwise return None"""
    if not credentials:
        return None
    
    try:
        return AuthService.get_current_user(credentials, db)
    except HTTPException:
        return None