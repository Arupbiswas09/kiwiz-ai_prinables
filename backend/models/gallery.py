"""
Gallery and Explore models for Kiwiz Backend
Handles pre-generated content showcase and user galleries
"""

from datetime import datetime
from typing import Optional, List
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl

class ContentCategory(str, Enum):
    """Content categories for gallery"""
    ANIMALS = "animals"
    ALPHABET = "alphabet"
    NUMBERS = "numbers"
    NATURE = "nature"
    VEHICLES = "vehicles"
    FANTASY = "fantasy"
    HOLIDAYS = "holidays"
    EDUCATIONAL = "educational"

class ContentDifficulty(str, Enum):
    """Content difficulty levels"""
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"

class GalleryItem(BaseModel):
    """Gallery item model"""
    id: str
    title: str
    description: Optional[str] = None
    image_url: HttpUrl
    thumbnail_url: HttpUrl
    generation_type: str = Field(..., pattern="^(coloring|tracing|drawing)$")
    category: ContentCategory
    difficulty: ContentDifficulty
    tags: List[str] = []
    is_featured: bool = False
    is_premium: bool = False
    download_count: int = 0
    like_count: int = 0
    created_at: datetime
    created_by: Optional[str] = None  # User ID if user-generated
    prompt_used: Optional[str] = None

class GalleryResponse(BaseModel):
    """Gallery response with pagination"""
    items: List[GalleryItem]
    total: int
    page: int
    per_page: int
    has_next: bool
    has_prev: bool

class GalleryFilter(BaseModel):
    """Gallery filtering options"""
    category: Optional[ContentCategory] = None
    generation_type: Optional[str] = Field(None, pattern="^(coloring|tracing|drawing)$")
    difficulty: Optional[ContentDifficulty] = None
    is_featured: Optional[bool] = None
    is_premium: Optional[bool] = None
    tags: Optional[List[str]] = None
    search_query: Optional[str] = None

class UserGallery(BaseModel):
    """User's personal gallery"""
    user_id: str
    items: List[GalleryItem]
    total_items: int
    public_items: int
    private_items: int

class GalleryItemCreate(BaseModel):
    """Create gallery item request"""
    title: str = Field(..., min_length=3, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    generation_type: str = Field(..., pattern="^(coloring|tracing|drawing)$")
    category: ContentCategory
    difficulty: ContentDifficulty
    tags: List[str] = Field(default_factory=list, max_items=10)
    is_public: bool = True
    prompt_used: Optional[str] = None

class GalleryItemUpdate(BaseModel):
    """Update gallery item request"""
    title: Optional[str] = Field(None, min_length=3, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[ContentCategory] = None
    difficulty: Optional[ContentDifficulty] = None
    tags: Optional[List[str]] = Field(None, max_items=10)
    is_public: Optional[bool] = None

class GalleryStats(BaseModel):
    """Gallery statistics"""
    total_items: int
    items_by_category: dict
    items_by_type: dict
    items_by_difficulty: dict
    featured_items: int
    premium_items: int
    total_downloads: int
    total_likes: int

class FeaturedContent(BaseModel):
    """Featured content for homepage"""
    featured_items: List[GalleryItem]
    trending_items: List[GalleryItem]
    new_items: List[GalleryItem]
    categories: List[dict]  # Category with sample items

class ContentInteraction(BaseModel):
    """User interaction with content"""
    user_id: str
    item_id: str
    action: str = Field(..., pattern="^(like|download|share|report)$")
    timestamp: datetime

class ContentReport(BaseModel):
    """Content reporting for moderation"""
    item_id: str
    user_id: str
    reason: str = Field(..., pattern="^(inappropriate|copyright|spam|other)$")
    description: Optional[str] = Field(None, max_length=500)
    timestamp: datetime