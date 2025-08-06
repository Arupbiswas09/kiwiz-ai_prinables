"""Models package for Kiwiz Backend
Exports all Pydantic models for easy import"""

from .schemas import (
    GenerationRequest,
    GenerationResponse,
    JobStatus,
    PDFRequest,
    ComfyUIRequest,
    ImageResult,
    UploadRequest,
    UploadResponse,
    WebSocketMessage,
    QueueUpdate,
    SystemStats,
    ContentSafetyResult
)

from .user import (
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
    TokenResponse,
    PasswordReset,
    PasswordResetConfirm,
    SubscriptionUpdate,
    UserUsageStats,
    User,
    UserRole,
    SubscriptionStatus
)

from .gallery import (
    GalleryItem,
    GalleryResponse,
    GalleryFilter,
    UserGallery,
    GalleryItemCreate,
    GalleryItemUpdate,
    GalleryStats,
    FeaturedContent,
    ContentInteraction,
    ContentReport,
    ContentCategory,
    ContentDifficulty
)

__all__ = [
    # Core schemas
    "GenerationRequest",
    "GenerationResponse", 
    "JobStatus",
    "PDFRequest",
    "ComfyUIRequest",
    "ImageResult",
    "UploadRequest",
    "UploadResponse",
    "WebSocketMessage",
    "QueueUpdate",
    "SystemStats",
    "ContentSafetyResult",
    
    # User models
    "UserCreate",
    "UserLogin",
    "UserResponse",
    "UserUpdate",
    "TokenResponse",
    "PasswordReset",
    "PasswordResetConfirm",
    "SubscriptionUpdate",
    "UserUsageStats",
    "User",
    "UserRole",
    "SubscriptionStatus",
    
    # Gallery models
    "GalleryItem",
    "GalleryResponse",
    "GalleryFilter",
    "UserGallery",
    "GalleryItemCreate",
    "GalleryItemUpdate",
    "GalleryStats",
    "FeaturedContent",
    "ContentInteraction",
    "ContentReport",
    "ContentCategory",
    "ContentDifficulty"
]