"""
Gallery Service for Kiwiz Backend
Handles gallery management, content curation, and explore page functionality
"""

import os
import json
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import redis
from PIL import Image

from models.gallery import (
    GalleryItem, GalleryResponse, GalleryFilter, UserGallery,
    GalleryItemCreate, GalleryItemUpdate, GalleryStats,
    FeaturedContent, ContentInteraction, ContentReport,
    ContentCategory, ContentDifficulty
)
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

class GalleryService:
    """Service for managing gallery content and explore page"""
    
    def __init__(self):
        self.redis_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            decode_responses=True
        )
        self.gallery_dir = os.path.join(settings.OUTPUT_DIR, "gallery")
        self.thumbnails_dir = os.path.join(self.gallery_dir, "thumbnails")
        
        # Create directories if they don't exist
        os.makedirs(self.gallery_dir, exist_ok=True)
        os.makedirs(self.thumbnails_dir, exist_ok=True)
    
    async def get_explore_gallery(self, filter_params: GalleryFilter) -> GalleryResponse:
        """Get gallery items for explore page with filtering and pagination"""
        try:
            # Build filter key for Redis
            filter_key = self._build_filter_key(filter_params)
            cache_key = f"gallery:explore:{filter_key}"
            
            # Try to get from cache first
            cached_result = self.redis_client.get(cache_key)
            if cached_result and not filter_params.force_refresh:
                logger.info("Returning cached gallery results")
                return GalleryResponse.parse_raw(cached_result)
            
            # Get all gallery items
            all_items = await self._get_all_gallery_items()
            
            # Apply filters
            filtered_items = self._apply_filters(all_items, filter_params)
            
            # Sort items
            sorted_items = self._sort_items(filtered_items, filter_params.sort_by)
            
            # Apply pagination
            start_idx = (filter_params.page - 1) * filter_params.limit
            end_idx = start_idx + filter_params.limit
            paginated_items = sorted_items[start_idx:end_idx]
            
            # Create response
            response = GalleryResponse(
                items=paginated_items,
                total_count=len(filtered_items),
                page=filter_params.page,
                limit=filter_params.limit,
                has_more=end_idx < len(filtered_items)
            )
            
            # Cache result for 5 minutes
            self.redis_client.setex(cache_key, 300, response.json())
            
            logger.info(f"Retrieved {len(paginated_items)} gallery items")
            return response
            
        except Exception as e:
            logger.error(f"Error getting explore gallery: {str(e)}")
            raise
    
    async def get_user_gallery(self, user_id: str, page: int = 1, limit: int = 20) -> UserGallery:
        """Get user's personal gallery"""
        try:
            # Get user's generated items
            user_items_key = f"user:gallery:{user_id}"
            user_item_ids = self.redis_client.lrange(user_items_key, 0, -1)
            
            # Get item details
            items = []
            for item_id in user_item_ids:
                item_data = self.redis_client.hgetall(f"gallery:item:{item_id}")
                if item_data:
                    items.append(GalleryItem(**item_data))
            
            # Sort by creation date (newest first)
            items.sort(key=lambda x: x.created_at, reverse=True)
            
            # Apply pagination
            start_idx = (page - 1) * limit
            end_idx = start_idx + limit
            paginated_items = items[start_idx:end_idx]
            
            # Get user stats
            stats = await self._get_user_stats(user_id)
            
            return UserGallery(
                user_id=user_id,
                items=paginated_items,
                total_count=len(items),
                page=page,
                limit=limit,
                has_more=end_idx < len(items),
                stats=stats
            )
            
        except Exception as e:
            logger.error(f"Error getting user gallery: {str(e)}")
            raise
    
    async def add_gallery_item(self, item_create: GalleryItemCreate, user_id: str) -> GalleryItem:
        """Add new item to gallery"""
        try:
            # Generate item ID
            item_id = str(uuid.uuid4())
            
            # Create thumbnail
            thumbnail_path = await self._create_thumbnail(item_create.image_path)
            
            # Create gallery item
            gallery_item = GalleryItem(
                id=item_id,
                title=item_create.title,
                description=item_create.description,
                image_path=item_create.image_path,
                thumbnail_path=thumbnail_path,
                category=item_create.category,
                difficulty=item_create.difficulty,
                tags=item_create.tags,
                user_id=user_id,
                is_featured=False,
                is_public=item_create.is_public,
                likes_count=0,
                downloads_count=0,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            # Save to Redis
            item_key = f"gallery:item:{item_id}"
            self.redis_client.hset(item_key, mapping=gallery_item.dict())
            
            # Add to user's gallery
            user_gallery_key = f"user:gallery:{user_id}"
            self.redis_client.lpush(user_gallery_key, item_id)
            
            # Add to public gallery if public
            if item_create.is_public:
                public_gallery_key = "gallery:public"
                self.redis_client.lpush(public_gallery_key, item_id)
            
            # Add to category index
            category_key = f"gallery:category:{item_create.category.value}"
            self.redis_client.lpush(category_key, item_id)
            
            # Clear relevant caches
            self._clear_gallery_caches()
            
            logger.info(f"Added gallery item: {item_id}")
            return gallery_item
            
        except Exception as e:
            logger.error(f"Error adding gallery item: {str(e)}")
            raise
    
    async def update_gallery_item(self, item_id: str, item_update: GalleryItemUpdate, 
                                user_id: str) -> Optional[GalleryItem]:
        """Update gallery item"""
        try:
            item_key = f"gallery:item:{item_id}"
            item_data = self.redis_client.hgetall(item_key)
            
            if not item_data:
                return None
            
            # Check if user owns the item
            if item_data.get('user_id') != user_id:
                raise PermissionError("User does not own this gallery item")
            
            # Update fields
            update_data = item_update.dict(exclude_unset=True)
            update_data['updated_at'] = datetime.utcnow().isoformat()
            
            # Update in Redis
            self.redis_client.hset(item_key, mapping=update_data)
            
            # Get updated item
            updated_data = self.redis_client.hgetall(item_key)
            updated_item = GalleryItem(**updated_data)
            
            # Clear relevant caches
            self._clear_gallery_caches()
            
            logger.info(f"Updated gallery item: {item_id}")
            return updated_item
            
        except Exception as e:
            logger.error(f"Error updating gallery item: {str(e)}")
            raise
    
    async def delete_gallery_item(self, item_id: str, user_id: str) -> bool:
        """Delete gallery item"""
        try:
            item_key = f"gallery:item:{item_id}"
            item_data = self.redis_client.hgetall(item_key)
            
            if not item_data:
                return False
            
            # Check if user owns the item
            if item_data.get('user_id') != user_id:
                raise PermissionError("User does not own this gallery item")
            
            # Remove from all indexes
            user_gallery_key = f"user:gallery:{user_id}"
            self.redis_client.lrem(user_gallery_key, 0, item_id)
            
            public_gallery_key = "gallery:public"
            self.redis_client.lrem(public_gallery_key, 0, item_id)
            
            category = item_data.get('category')
            if category:
                category_key = f"gallery:category:{category}"
                self.redis_client.lrem(category_key, 0, item_id)
            
            # Delete item data
            self.redis_client.delete(item_key)
            
            # Delete image files
            image_path = item_data.get('image_path')
            thumbnail_path = item_data.get('thumbnail_path')
            
            if image_path and os.path.exists(image_path):
                os.remove(image_path)
            if thumbnail_path and os.path.exists(thumbnail_path):
                os.remove(thumbnail_path)
            
            # Clear relevant caches
            self._clear_gallery_caches()
            
            logger.info(f"Deleted gallery item: {item_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting gallery item: {str(e)}")
            raise
    
    async def like_item(self, item_id: str, user_id: str) -> bool:
        """Like/unlike a gallery item"""
        try:
            item_key = f"gallery:item:{item_id}"
            likes_key = f"gallery:likes:{item_id}"
            user_likes_key = f"user:likes:{user_id}"
            
            # Check if item exists
            if not self.redis_client.exists(item_key):
                return False
            
            # Check if user already liked
            is_liked = self.redis_client.sismember(likes_key, user_id)
            
            if is_liked:
                # Unlike
                self.redis_client.srem(likes_key, user_id)
                self.redis_client.srem(user_likes_key, item_id)
                self.redis_client.hincrby(item_key, 'likes_count', -1)
                action = "unliked"
            else:
                # Like
                self.redis_client.sadd(likes_key, user_id)
                self.redis_client.sadd(user_likes_key, item_id)
                self.redis_client.hincrby(item_key, 'likes_count', 1)
                action = "liked"
            
            logger.info(f"User {user_id} {action} item {item_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error liking item: {str(e)}")
            return False
    
    async def download_item(self, item_id: str, user_id: str) -> Optional[str]:
        """Record download and return file path"""
        try:
            item_key = f"gallery:item:{item_id}"
            item_data = self.redis_client.hgetall(item_key)
            
            if not item_data:
                return None
            
            # Increment download count
            self.redis_client.hincrby(item_key, 'downloads_count', 1)
            
            # Record user download
            user_downloads_key = f"user:downloads:{user_id}"
            download_record = {
                'item_id': item_id,
                'downloaded_at': datetime.utcnow().isoformat()
            }
            self.redis_client.lpush(user_downloads_key, json.dumps(download_record))
            
            logger.info(f"User {user_id} downloaded item {item_id}")
            return item_data.get('image_path')
            
        except Exception as e:
            logger.error(f"Error recording download: {str(e)}")
            return None
    
    async def get_featured_content(self) -> List[FeaturedContent]:
        """Get featured content for homepage"""
        try:
            featured_key = "gallery:featured"
            cached_featured = self.redis_client.get(featured_key)
            
            if cached_featured:
                featured_data = json.loads(cached_featured)
                return [FeaturedContent(**item) for item in featured_data]
            
            # Get featured items from database/Redis
            featured_items = []
            featured_ids = self.redis_client.smembers("gallery:featured:ids")
            
            for item_id in featured_ids:
                item_data = self.redis_client.hgetall(f"gallery:item:{item_id}")
                if item_data:
                    featured_items.append(FeaturedContent(
                        id=item_id,
                        title=item_data.get('title', ''),
                        description=item_data.get('description', ''),
                        image_path=item_data.get('image_path', ''),
                        thumbnail_path=item_data.get('thumbnail_path', ''),
                        category=ContentCategory(item_data.get('category', 'animals')),
                        featured_until=datetime.utcnow() + timedelta(days=7)
                    ))
            
            # Cache for 1 hour
            self.redis_client.setex(featured_key, 3600, json.dumps([item.dict() for item in featured_items]))
            
            return featured_items
            
        except Exception as e:
            logger.error(f"Error getting featured content: {str(e)}")
            return []
    
    async def get_gallery_stats(self) -> GalleryStats:
        """Get overall gallery statistics"""
        try:
            # Get total counts
            total_items = len(self.redis_client.lrange("gallery:public", 0, -1))
            total_downloads = sum(int(self.redis_client.hget(f"gallery:item:{item_id}", 'downloads_count') or 0)
                                for item_id in self.redis_client.lrange("gallery:public", 0, -1))
            total_likes = sum(int(self.redis_client.hget(f"gallery:item:{item_id}", 'likes_count') or 0)
                            for item_id in self.redis_client.lrange("gallery:public", 0, -1))
            
            # Get category distribution
            category_distribution = {}
            for category in ContentCategory:
                count = len(self.redis_client.lrange(f"gallery:category:{category.value}", 0, -1))
                category_distribution[category.value] = count
            
            # Get recent activity (last 24 hours)
            recent_uploads = self._count_recent_uploads()
            
            return GalleryStats(
                total_items=total_items,
                total_downloads=total_downloads,
                total_likes=total_likes,
                category_distribution=category_distribution,
                recent_uploads=recent_uploads
            )
            
        except Exception as e:
            logger.error(f"Error getting gallery stats: {str(e)}")
            raise
    
    # Private helper methods
    async def _get_all_gallery_items(self) -> List[GalleryItem]:
        """Get all public gallery items"""
        try:
            public_item_ids = self.redis_client.lrange("gallery:public", 0, -1)
            items = []
            
            for item_id in public_item_ids:
                item_data = self.redis_client.hgetall(f"gallery:item:{item_id}")
                if item_data:
                    items.append(GalleryItem(**item_data))
            
            return items
            
        except Exception as e:
            logger.error(f"Error getting all gallery items: {str(e)}")
            return []
    
    def _apply_filters(self, items: List[GalleryItem], filters: GalleryFilter) -> List[GalleryItem]:
        """Apply filters to gallery items"""
        filtered_items = items
        
        # Filter by category
        if filters.category:
            filtered_items = [item for item in filtered_items if item.category == filters.category]
        
        # Filter by difficulty
        if filters.difficulty:
            filtered_items = [item for item in filtered_items if item.difficulty == filters.difficulty]
        
        # Filter by tags
        if filters.tags:
            filtered_items = [item for item in filtered_items 
                            if any(tag in item.tags for tag in filters.tags)]
        
        # Filter by search query
        if filters.search_query:
            query = filters.search_query.lower()
            filtered_items = [item for item in filtered_items 
                            if query in item.title.lower() or 
                               query in item.description.lower() or
                               any(query in tag.lower() for tag in item.tags)]
        
        return filtered_items
    
    def _sort_items(self, items: List[GalleryItem], sort_by: str) -> List[GalleryItem]:
        """Sort gallery items"""
        if sort_by == "newest":
            return sorted(items, key=lambda x: x.created_at, reverse=True)
        elif sort_by == "oldest":
            return sorted(items, key=lambda x: x.created_at)
        elif sort_by == "most_liked":
            return sorted(items, key=lambda x: x.likes_count, reverse=True)
        elif sort_by == "most_downloaded":
            return sorted(items, key=lambda x: x.downloads_count, reverse=True)
        else:
            return items
    
    def _build_filter_key(self, filters: GalleryFilter) -> str:
        """Build cache key from filter parameters"""
        key_parts = [
            f"cat:{filters.category.value if filters.category else 'all'}",
            f"diff:{filters.difficulty.value if filters.difficulty else 'all'}",
            f"tags:{','.join(filters.tags) if filters.tags else 'none'}",
            f"search:{filters.search_query or 'none'}",
            f"sort:{filters.sort_by}",
            f"page:{filters.page}",
            f"limit:{filters.limit}"
        ]
        return ":".join(key_parts)
    
    async def _create_thumbnail(self, image_path: str) -> str:
        """Create thumbnail for gallery item"""
        try:
            with Image.open(image_path) as img:
                # Create thumbnail
                thumbnail_size = (300, 300)
                img.thumbnail(thumbnail_size, Image.Resampling.LANCZOS)
                
                # Save thumbnail
                filename = os.path.basename(image_path)
                name, ext = os.path.splitext(filename)
                thumbnail_filename = f"{name}_thumb{ext}"
                thumbnail_path = os.path.join(self.thumbnails_dir, thumbnail_filename)
                
                img.save(thumbnail_path, quality=85, optimize=True)
                return thumbnail_path
                
        except Exception as e:
            logger.error(f"Error creating thumbnail: {str(e)}")
            return image_path
    
    async def _get_user_stats(self, user_id: str) -> Dict[str, Any]:
        """Get user's gallery statistics"""
        try:
            user_items = self.redis_client.lrange(f"user:gallery:{user_id}", 0, -1)
            user_likes = self.redis_client.scard(f"user:likes:{user_id}")
            user_downloads = self.redis_client.llen(f"user:downloads:{user_id}")
            
            return {
                "total_items": len(user_items),
                "total_likes_given": user_likes,
                "total_downloads": user_downloads
            }
            
        except Exception as e:
            logger.error(f"Error getting user stats: {str(e)}")
            return {}
    
    def _clear_gallery_caches(self):
        """Clear gallery-related caches"""
        try:
            # Get all cache keys that start with gallery:explore:
            cache_keys = self.redis_client.keys("gallery:explore:*")
            if cache_keys:
                self.redis_client.delete(*cache_keys)
            
            # Clear featured content cache
            self.redis_client.delete("gallery:featured")
            
        except Exception as e:
            logger.error(f"Error clearing gallery caches: {str(e)}")
    
    def _count_recent_uploads(self) -> int:
        """Count uploads in the last 24 hours"""
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=24)
            recent_count = 0
            
            public_item_ids = self.redis_client.lrange("gallery:public", 0, -1)
            for item_id in public_item_ids:
                item_data = self.redis_client.hgetall(f"gallery:item:{item_id}")
                if item_data:
                    created_at = datetime.fromisoformat(item_data.get('created_at', ''))
                    if created_at > cutoff_time:
                        recent_count += 1
            
            return recent_count
            
        except Exception as e:
            logger.error(f"Error counting recent uploads: {str(e)}")
            return 0