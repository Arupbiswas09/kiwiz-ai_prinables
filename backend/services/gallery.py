"""
Gallery service for Kiwiz Backend
"""

import json
import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, and_, or_
from fastapi import HTTPException, status

from database import (
    GalleryItemDB, UserDB, ContentInteractionDB, ContentReportDB, 
    user_likes
)
from models.gallery import (
    GalleryItem, GalleryResponse, GalleryFilter, GalleryItemCreate,
    GalleryItemUpdate, GalleryStats, FeaturedContent, ContentInteraction,
    ContentReport, ContentCategory, ContentDifficulty
)

class GalleryService:
    """Gallery service for managing gallery items"""
    
    @staticmethod
    def create_gallery_item(
        item_data: GalleryItemCreate,
        creator_id: str,
        db: Session
    ) -> GalleryItem:
        """Create a new gallery item"""
        
        # Validate category and difficulty
        try:
            ContentCategory(item_data.category)
            ContentDifficulty(item_data.difficulty)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid category or difficulty: {str(e)}"
            )
        
        # Create database item
        db_item = GalleryItemDB(
            title=item_data.title,
            description=item_data.description,
            image_url=item_data.image_url,
            thumbnail_url=item_data.thumbnail_url,
            generation_type=item_data.generation_type,
            category=item_data.category,
            difficulty=item_data.difficulty,
            tags=json.dumps(item_data.tags) if item_data.tags else None,
            is_premium=item_data.is_premium,
            is_public=item_data.is_public,
            created_by=creator_id,
            prompt_used=item_data.prompt_used
        )
        
        db.add(db_item)
        db.commit()
        db.refresh(db_item)
        
        return GalleryService._db_to_model(db_item)
    
    @staticmethod
    def get_gallery_items(
        filters: GalleryFilter,
        skip: int = 0,
        limit: int = 20,
        db: Session = None
    ) -> GalleryResponse:
        """Get gallery items with filters"""
        
        query = db.query(GalleryItemDB).filter(GalleryItemDB.is_public == True)
        
        # Apply filters
        if filters.category:
            query = query.filter(GalleryItemDB.category == filters.category)
        
        if filters.difficulty:
            query = query.filter(GalleryItemDB.difficulty == filters.difficulty)
        
        if filters.generation_type:
            query = query.filter(GalleryItemDB.generation_type == filters.generation_type)
        
        if filters.is_featured is not None:
            query = query.filter(GalleryItemDB.is_featured == filters.is_featured)
        
        if filters.is_premium is not None:
            query = query.filter(GalleryItemDB.is_premium == filters.is_premium)
        
        if filters.search:
            search_term = f"%{filters.search}%"
            query = query.filter(
                or_(
                    GalleryItemDB.title.ilike(search_term),
                    GalleryItemDB.description.ilike(search_term),
                    GalleryItemDB.tags.ilike(search_term)
                )
            )
        
        if filters.tags:
            for tag in filters.tags:
                query = query.filter(GalleryItemDB.tags.ilike(f"%{tag}%"))
        
        # Apply sorting
        if filters.sort_by == "newest":
            query = query.order_by(desc(GalleryItemDB.created_at))
        elif filters.sort_by == "oldest":
            query = query.order_by(GalleryItemDB.created_at)
        elif filters.sort_by == "most_liked":
            query = query.order_by(desc(GalleryItemDB.like_count))
        elif filters.sort_by == "most_downloaded":
            query = query.order_by(desc(GalleryItemDB.download_count))
        else:
            query = query.order_by(desc(GalleryItemDB.created_at))
        
        # Get total count
        total = query.count()
        
        # Apply pagination
        items = query.offset(skip).limit(limit).all()
        
        # Convert to models
        gallery_items = [GalleryService._db_to_model(item) for item in items]
        
        return GalleryResponse(
            items=gallery_items,
            total=total,
            page=skip // limit + 1,
            per_page=limit,
            has_next=skip + limit < total
        )
    
    @staticmethod
    def get_gallery_item(item_id: str, db: Session) -> GalleryItem:
        """Get a single gallery item"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        return GalleryService._db_to_model(db_item)
    
    @staticmethod
    def update_gallery_item(
        item_id: str,
        update_data: GalleryItemUpdate,
        user_id: str,
        db: Session
    ) -> GalleryItem:
        """Update a gallery item"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        # Check permissions
        user = db.query(UserDB).filter(UserDB.id == user_id).first()
        if db_item.created_by != user_id and user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to update this item"
            )
        
        # Update fields
        update_dict = update_data.dict(exclude_unset=True)
        for field, value in update_dict.items():
            if field == "tags" and value is not None:
                setattr(db_item, field, json.dumps(value))
            else:
                setattr(db_item, field, value)
        
        db.commit()
        db.refresh(db_item)
        
        return GalleryService._db_to_model(db_item)
    
    @staticmethod
    def delete_gallery_item(item_id: str, user_id: str, db: Session) -> bool:
        """Delete a gallery item"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        # Check permissions
        user = db.query(UserDB).filter(UserDB.id == user_id).first()
        if db_item.created_by != user_id and user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to delete this item"
            )
        
        # Delete associated files
        try:
            if os.path.exists(db_item.image_url):
                os.remove(db_item.image_url)
            if os.path.exists(db_item.thumbnail_url):
                os.remove(db_item.thumbnail_url)
        except Exception as e:
            print(f"Warning: Could not delete files: {e}")
        
        db.delete(db_item)
        db.commit()
        
        return True
    
    @staticmethod
    def like_item(item_id: str, user_id: str, db: Session) -> bool:
        """Like or unlike a gallery item"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        user = db.query(UserDB).filter(UserDB.id == user_id).first()
        
        # Check if already liked
        existing_like = db.query(user_likes).filter(
            and_(
                user_likes.c.user_id == user_id,
                user_likes.c.gallery_item_id == item_id
            )
        ).first()
        
        if existing_like:
            # Unlike
            db.execute(
                user_likes.delete().where(
                    and_(
                        user_likes.c.user_id == user_id,
                        user_likes.c.gallery_item_id == item_id
                    )
                )
            )
            db_item.like_count = max(0, db_item.like_count - 1)
            liked = False
        else:
            # Like
            db.execute(
                user_likes.insert().values(
                    user_id=user_id,
                    gallery_item_id=item_id
                )
            )
            db_item.like_count += 1
            liked = True
        
        # Record interaction
        interaction = ContentInteractionDB(
            user_id=user_id,
            gallery_item_id=item_id,
            action="like" if liked else "unlike"
        )
        db.add(interaction)
        
        db.commit()
        return liked
    
    @staticmethod
    def download_item(item_id: str, user_id: str, db: Session) -> str:
        """Record download and return file path"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        # Check if file exists
        if not os.path.exists(db_item.image_url):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Image file not found"
            )
        
        # Increment download count
        db_item.download_count += 1
        
        # Record interaction
        interaction = ContentInteractionDB(
            user_id=user_id,
            gallery_item_id=item_id,
            action="download"
        )
        db.add(interaction)
        
        db.commit()
        
        return db_item.image_url
    
    @staticmethod
    def report_content(
        item_id: str,
        user_id: str,
        reason: str,
        description: Optional[str],
        db: Session
    ) -> bool:
        """Report inappropriate content"""
        db_item = db.query(GalleryItemDB).filter(GalleryItemDB.id == item_id).first()
        
        if not db_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Gallery item not found"
            )
        
        # Check if user already reported this item
        existing_report = db.query(ContentReportDB).filter(
            and_(
                ContentReportDB.gallery_item_id == item_id,
                ContentReportDB.user_id == user_id
            )
        ).first()
        
        if existing_report:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You have already reported this item"
            )
        
        # Create report
        report = ContentReportDB(
            gallery_item_id=item_id,
            user_id=user_id,
            reason=reason,
            description=description
        )
        
        db.add(report)
        db.commit()
        
        return True
    
    @staticmethod
    def get_user_gallery(user_id: str, skip: int = 0, limit: int = 20, db: Session = None) -> GalleryResponse:
        """Get user's own gallery items"""
        query = db.query(GalleryItemDB).filter(GalleryItemDB.created_by == user_id)
        query = query.order_by(desc(GalleryItemDB.created_at))
        
        total = query.count()
        items = query.offset(skip).limit(limit).all()
        
        gallery_items = [GalleryService._db_to_model(item) for item in items]
        
        return GalleryResponse(
            items=gallery_items,
            total=total,
            page=skip // limit + 1,
            per_page=limit,
            has_next=skip + limit < total
        )
    
    @staticmethod
    def get_featured_content(limit: int = 10, db: Session = None) -> List[FeaturedContent]:
        """Get featured content"""
        items = db.query(GalleryItemDB).filter(
            and_(
                GalleryItemDB.is_featured == True,
                GalleryItemDB.is_public == True
            )
        ).order_by(desc(GalleryItemDB.like_count)).limit(limit).all()
        
        featured_items = []
        for item in items:
            featured_items.append(FeaturedContent(
                id=item.id,
                title=item.title,
                thumbnail_url=item.thumbnail_url,
                category=item.category,
                like_count=item.like_count,
                download_count=item.download_count
            ))
        
        return featured_items
    
    @staticmethod
    def get_gallery_stats(db: Session) -> GalleryStats:
        """Get gallery statistics"""
        total_items = db.query(GalleryItemDB).count()
        public_items = db.query(GalleryItemDB).filter(GalleryItemDB.is_public == True).count()
        featured_items = db.query(GalleryItemDB).filter(GalleryItemDB.is_featured == True).count()
        
        # Category breakdown
        category_stats = db.query(
            GalleryItemDB.category,
            func.count(GalleryItemDB.id)
        ).group_by(GalleryItemDB.category).all()
        
        categories = {category: count for category, count in category_stats}
        
        # Generation type breakdown
        type_stats = db.query(
            GalleryItemDB.generation_type,
            func.count(GalleryItemDB.id)
        ).group_by(GalleryItemDB.generation_type).all()
        
        generation_types = {gen_type: count for gen_type, count in type_stats}
        
        return GalleryStats(
            total_items=total_items,
            public_items=public_items,
            featured_items=featured_items,
            categories=categories,
            generation_types=generation_types
        )
    
    @staticmethod
    def _db_to_model(db_item: GalleryItemDB) -> GalleryItem:
        """Convert database model to Pydantic model"""
        tags = json.loads(db_item.tags) if db_item.tags else []
        
        return GalleryItem(
            id=db_item.id,
            title=db_item.title,
            description=db_item.description,
            image_url=db_item.image_url,
            thumbnail_url=db_item.thumbnail_url,
            generation_type=db_item.generation_type,
            category=db_item.category,
            difficulty=db_item.difficulty,
            tags=tags,
            is_featured=db_item.is_featured,
            is_premium=db_item.is_premium,
            is_public=db_item.is_public,
            download_count=db_item.download_count,
            like_count=db_item.like_count,
            created_at=db_item.created_at,
            created_by=db_item.created_by
        )