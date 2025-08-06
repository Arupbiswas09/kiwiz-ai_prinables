"""
Gallery Routes for Kiwiz Backend
Handles explore page, user galleries, and content management
"""

from fastapi import APIRouter, HTTPException, Depends, Query, status
from sqlalchemy.orm import Session
from typing import Optional, List

from models.gallery import (
    GalleryResponse, GalleryFilter, UserGallery, GalleryItemCreate,
    GalleryItemUpdate, GalleryStats, FeaturedContent, ContentCategory,
    ContentDifficulty
)
from services.gallery import GalleryService
from services.auth import get_current_active_user
from database import get_db
import structlog

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/gallery", tags=["gallery"])

@router.get("/explore", response_model=GalleryResponse)
def get_explore_gallery(
    category: Optional[ContentCategory] = Query(None, description="Filter by category"),
    difficulty: Optional[ContentDifficulty] = Query(None, description="Filter by difficulty"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags"),
    search_query: Optional[str] = Query(None, description="Search query"),
    sort_by: str = Query("newest", description="Sort by: newest, oldest, most_liked, most_downloaded"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db)
):
    """Get gallery items for explore page"""
    try:
        # Create filter object
        filter_params = GalleryFilter(
            category=category,
            difficulty=difficulty,
            tags=tags or [],
            search_query=search_query,
            sort_by=sort_by,
            page=page,
            limit=limit
        )
        
        # Get gallery items
        gallery_response = GalleryService.get_gallery_items(db, filter_params)
        
        logger.info(f"Explore gallery requested: {len(gallery_response.items)} items returned")
        return gallery_response
        
    except Exception as e:
        logger.error(f"Error getting explore gallery: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get gallery items"
        )

@router.get("/user", response_model=UserGallery)
def get_user_gallery(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get current user's gallery"""
    try:
        user_gallery = GalleryService.get_user_gallery(db, current_user.id, page, limit)
        
        logger.info(f"User gallery requested: {current_user.id}")
        return user_gallery
        
    except Exception as e:
        logger.error(f"Error getting user gallery: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user gallery"
        )

@router.post("/items")
def add_gallery_item(
    item_create: GalleryItemCreate,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Add new item to gallery"""
    try:
        gallery_item = GalleryService.create_gallery_item(db, item_create, current_user.id)
        
        logger.info(f"Gallery item added: {gallery_item.id} by user {current_user.id}")
        return gallery_item
        
    except Exception as e:
        logger.error(f"Error adding gallery item: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add gallery item"
        )

@router.put("/items/{item_id}")
def update_gallery_item(
    item_id: str,
    item_update: GalleryItemUpdate,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Update gallery item"""
    try:
        updated_item = GalleryService.update_gallery_item(db, item_id, item_update, current_user.id)
        
        if not updated_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        logger.info(f"Gallery item updated: {item_id} by user {current_user.id}")
        return updated_item
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating gallery item: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update gallery item"
        )

@router.delete("/items/{item_id}")
def delete_gallery_item(
    item_id: str,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete gallery item"""
    try:
        success = GalleryService.delete_gallery_item(db, item_id, current_user.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        logger.info(f"Gallery item deleted: {item_id} by user {current_user.id}")
        return {"message": "Gallery item deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting gallery item: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete gallery item"
        )

@router.post("/items/{item_id}/like")
def like_gallery_item(
    item_id: str,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Like/unlike a gallery item"""
    try:
        success = GalleryService.like_item(db, item_id, current_user.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        logger.info(f"Gallery item liked/unliked: {item_id} by user {current_user.id}")
        return {"message": "Like status updated"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error liking gallery item: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update like status"
        )

@router.post("/items/{item_id}/download")
def download_gallery_item(
    item_id: str,
    current_user = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Download a gallery item"""
    try:
        file_path = GalleryService.download_item(db, item_id, current_user.id)
        
        if not file_path:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        logger.info(f"Gallery item downloaded: {item_id} by user {current_user.id}")
        
        # In a real implementation, you would return the file
        # For now, return the file path
        return {
            "message": "Download recorded",
            "file_path": file_path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error downloading gallery item: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to download item"
        )

@router.get("/featured", response_model=List[FeaturedContent])
def get_featured_content(db: Session = Depends(get_db)):
    """Get featured content for homepage"""
    try:
        featured_content = GalleryService.get_featured_content(db)
        
        logger.info(f"Featured content requested: {len(featured_content)} items")
        return featured_content
        
    except Exception as e:
        logger.error(f"Error getting featured content: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get featured content"
        )

@router.get("/stats", response_model=GalleryStats)
def get_gallery_stats(db: Session = Depends(get_db)):
    """Get gallery statistics"""
    try:
        stats = GalleryService.get_gallery_stats(db)
        
        logger.info("Gallery stats requested")
        return stats
        
    except Exception as e:
        logger.error(f"Error getting gallery stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get gallery statistics"
        )

@router.get("/categories")
async def get_categories():
    """Get available content categories"""
    try:
        categories = [
            {
                "value": category.value,
                "label": category.value.replace("_", " ").title()
            }
            for category in ContentCategory
        ]
        
        return {"categories": categories}
        
    except Exception as e:
        logger.error(f"Error getting categories: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get categories"
        )

@router.get("/difficulties")
async def get_difficulties():
    """Get available difficulty levels"""
    try:
        difficulties = [
            {
                "value": difficulty.value,
                "label": difficulty.value.replace("_", " ").title()
            }
            for difficulty in ContentDifficulty
        ]
        
        return {"difficulties": difficulties}
        
    except Exception as e:
        logger.error(f"Error getting difficulties: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get difficulties"
        )

@router.get("/user/{user_id}", response_model=UserGallery)
def get_public_user_gallery(
    user_id: str,
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db)
):
    """Get public gallery of a specific user"""
    try:
        # Only return public items for other users
        user_gallery = GalleryService.get_user_gallery(db, user_id, page, limit)
        
        # Filter to only public items
        public_items = [item for item in user_gallery.items if item.is_public]
        user_gallery.items = public_items
        user_gallery.total_count = len(public_items)
        
        logger.info(f"Public user gallery requested: {user_id}")
        return user_gallery
        
    except Exception as e:
        logger.error(f"Error getting public user gallery: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user gallery"
        )