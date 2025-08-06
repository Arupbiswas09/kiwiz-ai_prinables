"""
Authentication Routes for Kiwiz Backend
Handles user registration, login, logout, and profile management
"""

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional

from database import get_db
from models.user import (
    UserCreate, UserLogin, UserResponse, UserUpdate, 
    PasswordReset, PasswordResetConfirm, SubscriptionUpdate, TokenResponse
)
from services.auth import AuthService, get_current_user, get_current_active_user, require_admin
from utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])
security = HTTPBearer()

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    """Register a new user"""
    try:
        user = AuthService.register_user(user_data, db)
        logger.info(f"New user registered: {user.email}")
        return user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error registering user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed"
        )

@router.post("/login", response_model=TokenResponse)
async def login_user(login_data: UserLogin, db: Session = Depends(get_db)):
    """Authenticate user and return access token"""
    try:
        token_response = AuthService.authenticate_user(login_data, db)
        logger.info(f"User logged in: {login_data.email}")
        return token_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error logging in user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed"
        )

@router.post("/logout")
async def logout_user(current_user = Depends(get_current_active_user)):
    """Logout user (client should discard token)"""
    try:
        logger.info(f"User logged out: {current_user.id}")
        return {"message": "Successfully logged out"}
            
    except Exception as e:
        logger.error(f"Error logging out user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )

@router.get("/me", response_model=UserResponse)
async def get_user_profile(current_user = Depends(get_current_active_user)):
    """Get current user's profile"""
    try:
        return UserResponse(
            id=current_user.id,
            email=current_user.email,
            full_name=current_user.full_name,
            age=current_user.age,
            parent_email=current_user.parent_email,
            role=current_user.role,
            subscription_status=current_user.subscription_status,
            is_active=current_user.is_active,
            generation_count=current_user.generation_count,
            monthly_generation_limit=current_user.monthly_generation_limit,
            created_at=current_user.created_at,
            last_login=current_user.last_login
        )
        
    except Exception as e:
        logger.error(f"Error getting user profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get profile"
        )

@router.put("/profile", response_model=UserResponse)
async def update_user_profile(
    profile_update: UserUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update current user's profile"""
    try:
        user_id = current_user.get("user_id")
        updated_user = await auth_service.update_user_profile(user_id, profile_update)
        
        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        logger.info(f"User profile updated: {user_id}")
        return updated_user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update profile"
        )

@router.post("/password-reset")
async def request_password_reset(reset_data: PasswordReset, db: Session = Depends(get_db)):
    """Request password reset"""
    try:
        token = AuthService.create_password_reset_token(reset_data.email, db)
        logger.info(f"Password reset requested for: {reset_data.email}")
        
        # In a real application, you would send this token via email
        # For now, we'll return it in the response (NOT recommended for production)
        return {
            "message": "Password reset token generated",
            "token": token  # Remove this in production
        }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error requesting password reset: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process password reset request"
        )

@router.post("/password-reset/confirm")
async def confirm_password_reset(reset_data: PasswordResetConfirm, db: Session = Depends(get_db)):
    """Confirm password reset"""
    try:
        success = AuthService.reset_password(reset_data, db)
        
        if success:
            logger.info(f"Password reset confirmed")
            return {"message": "Password reset successfully"}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to reset password"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resetting password: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset failed"
        )

@router.get("/check-generation-limit")
async def check_generation_limit(current_user = Depends(get_current_active_user)):
    """Check if user can generate more images"""
    try:
        can_generate = AuthService.check_generation_limit(current_user)
        
        return {
            "can_generate": can_generate,
            "current_count": current_user.generation_count,
            "monthly_limit": current_user.monthly_generation_limit,
            "remaining": max(0, current_user.monthly_generation_limit - current_user.generation_count)
        }
        
    except Exception as e:
        logger.error(f"Error checking generation limit: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check generation limit"
        )

@router.get("/usage")
async def get_user_usage(current_user = Depends(get_current_active_user)):
    """Get current user's usage statistics"""
    try:
        return {
            "generation_count": current_user.generation_count,
            "monthly_limit": current_user.monthly_generation_limit,
            "remaining": max(0, current_user.monthly_generation_limit - current_user.generation_count),
            "role": current_user.role,
            "subscription_status": current_user.subscription_status
        }
        
    except Exception as e:
        logger.error(f"Error getting user usage: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get usage statistics"
        )

@router.post("/verify-token")
async def verify_token(current_user = Depends(get_current_active_user)):
    """Verify if token is valid"""
    try:
        return {
            "valid": True,
            "user_id": current_user.id,
            "email": current_user.email,
            "role": current_user.role
        }
        
    except Exception as e:
        logger.error(f"Error verifying token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )