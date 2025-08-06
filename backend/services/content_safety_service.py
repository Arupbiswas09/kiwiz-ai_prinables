"""
Content Safety Service for Kiwiz Backend
Handles content moderation, safety checks, and inappropriate content detection
"""

import re
import json
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import redis

from models.schemas import ContentSafetyResult
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

class ContentSafetyService:
    """Service for content safety and moderation"""
    
    def __init__(self):
        self.redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True
        )
        
        # Initialize safety filters
        self.forbidden_words = self._load_forbidden_words()
        self.inappropriate_patterns = self._load_inappropriate_patterns()
        self.safe_alternatives = self._load_safe_alternatives()
    
    async def check_prompt_safety(self, prompt: str, user_id: Optional[str] = None) -> ContentSafetyResult:
        """Check if a prompt is safe for children's content generation"""
        try:
            # Normalize prompt
            normalized_prompt = prompt.lower().strip()
            
            # Check for forbidden words
            forbidden_found = self._check_forbidden_words(normalized_prompt)
            
            # Check for inappropriate patterns
            patterns_found = self._check_inappropriate_patterns(normalized_prompt)
            
            # Check for violence/scary content
            violence_found = self._check_violence_content(normalized_prompt)
            
            # Check for adult themes
            adult_themes_found = self._check_adult_themes(normalized_prompt)
            
            # Combine all findings
            all_issues = forbidden_found + patterns_found + violence_found + adult_themes_found
            
            # Determine safety status
            is_safe = len(all_issues) == 0
            confidence = self._calculate_confidence(normalized_prompt, all_issues)
            
            # Get suggested alternatives
            alternatives = self._get_safe_alternatives(normalized_prompt, all_issues)
            
            # Log safety check
            if user_id:
                await self._log_safety_check(user_id, prompt, is_safe, all_issues)
            
            result = ContentSafetyResult(
                is_safe=is_safe,
                confidence=confidence,
                flagged_categories=list(set(all_issues)),
                suggested_alternatives=alternatives
            )
            
            logger.info(f"Prompt safety check: {'SAFE' if is_safe else 'UNSAFE'} - {len(all_issues)} issues found")
            return result
            
        except Exception as e:
            logger.error(f"Error checking prompt safety: {str(e)}")
            # Default to unsafe if error occurs
            return ContentSafetyResult(
                is_safe=False,
                confidence=0.0,
                flagged_categories=["error"],
                suggested_alternatives=["Please try a different prompt"]
            )
    
    async def check_image_safety(self, image_path: str, user_id: Optional[str] = None) -> ContentSafetyResult:
        """Check if an uploaded image is appropriate for children"""
        try:
            # For now, implement basic checks
            # In production, you would integrate with image moderation APIs
            
            # Check file size (very large files might be inappropriate)
            import os
            file_size = os.path.getsize(image_path)
            max_size = 10 * 1024 * 1024  # 10MB
            
            issues = []
            
            if file_size > max_size:
                issues.append("file_too_large")
            
            # Basic image analysis using PIL
            from PIL import Image
            try:
                with Image.open(image_path) as img:
                    # Check image dimensions
                    width, height = img.size
                    
                    # Very small images might be inappropriate
                    if width < 50 or height < 50:
                        issues.append("image_too_small")
                    
                    # Very large images might be inappropriate
                    if width > 4096 or height > 4096:
                        issues.append("image_too_large")
                    
                    # Check for transparency (might indicate inappropriate content)
                    if img.mode in ('RGBA', 'LA') or 'transparency' in img.info:
                        # This is just a basic check - transparency itself isn't bad
                        pass
                        
            except Exception as img_error:
                logger.error(f"Error analyzing image: {str(img_error)}")
                issues.append("image_analysis_failed")
            
            # Determine safety
            is_safe = len(issues) == 0
            confidence = 0.8 if is_safe else 0.3  # Basic confidence scoring
            
            # Log safety check
            if user_id:
                await self._log_safety_check(user_id, f"image:{image_path}", is_safe, issues)
            
            result = ContentSafetyResult(
                is_safe=is_safe,
                confidence=confidence,
                flagged_categories=issues,
                suggested_alternatives=["Please upload a clear, appropriate image"] if not is_safe else []
            )
            
            logger.info(f"Image safety check: {'SAFE' if is_safe else 'UNSAFE'} - {len(issues)} issues found")
            return result
            
        except Exception as e:
            logger.error(f"Error checking image safety: {str(e)}")
            return ContentSafetyResult(
                is_safe=False,
                confidence=0.0,
                flagged_categories=["error"],
                suggested_alternatives=["Please try uploading a different image"]
            )
    
    async def get_user_safety_history(self, user_id: str, limit: int = 50) -> List[Dict]:
        """Get user's content safety check history"""
        try:
            history_key = f"safety:history:{user_id}"
            history_data = self.redis_client.lrange(history_key, 0, limit - 1)
            
            history = []
            for entry in history_data:
                try:
                    history.append(json.loads(entry))
                except json.JSONDecodeError:
                    continue
            
            return history
            
        except Exception as e:
            logger.error(f"Error getting user safety history: {str(e)}")
            return []
    
    async def report_content(self, content_id: str, user_id: str, reason: str) -> bool:
        """Report inappropriate content"""
        try:
            report_data = {
                "content_id": content_id,
                "reporter_user_id": user_id,
                "reason": reason,
                "reported_at": datetime.utcnow().isoformat()
            }
            
            # Store report
            report_key = f"content:reports:{content_id}"
            self.redis_client.lpush(report_key, json.dumps(report_data))
            
            # Add to moderation queue
            moderation_queue_key = "moderation:queue"
            self.redis_client.lpush(moderation_queue_key, content_id)
            
            logger.info(f"Content reported: {content_id} by user {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error reporting content: {str(e)}")
            return False
    
    async def get_moderation_queue(self, limit: int = 100) -> List[Dict]:
        """Get content pending moderation"""
        try:
            queue_key = "moderation:queue"
            content_ids = self.redis_client.lrange(queue_key, 0, limit - 1)
            
            moderation_items = []
            for content_id in content_ids:
                # Get reports for this content
                reports_key = f"content:reports:{content_id}"
                reports_data = self.redis_client.lrange(reports_key, 0, -1)
                
                reports = []
                for report in reports_data:
                    try:
                        reports.append(json.loads(report))
                    except json.JSONDecodeError:
                        continue
                
                if reports:
                    moderation_items.append({
                        "content_id": content_id,
                        "reports": reports,
                        "report_count": len(reports)
                    })
            
            return moderation_items
            
        except Exception as e:
            logger.error(f"Error getting moderation queue: {str(e)}")
            return []
    
    # Private helper methods
    def _load_forbidden_words(self) -> List[str]:
        """Load list of forbidden words"""
        # Basic list - in production, load from database or config file
        return [
            'violence', 'violent', 'kill', 'death', 'blood', 'gore',
            'scary', 'horror', 'nightmare', 'demon', 'devil', 'evil',
            'weapon', 'gun', 'knife', 'sword', 'bomb', 'explosion',
            'adult', 'sexy', 'nude', 'naked', 'inappropriate',
            'hate', 'racism', 'discrimination', 'offensive',
            'drug', 'alcohol', 'cigarette', 'smoking',
            'gambling', 'casino', 'bet', 'money',
            'political', 'religion', 'religious'
        ]
    
    def _load_inappropriate_patterns(self) -> List[str]:
        """Load regex patterns for inappropriate content"""
        return [
            r'\b(very\s+)?(scary|frightening|terrifying)\b',
            r'\b(blood|gore|violence)\b',
            r'\b(adult|mature|18\+)\b',
            r'\b(weapon|gun|knife|sword)\b',
            r'\b(hate|racism|discrimination)\b'
        ]
    
    def _load_safe_alternatives(self) -> Dict[str, List[str]]:
        """Load safe alternatives for inappropriate content"""
        return {
            'scary': ['friendly', 'cute', 'happy', 'colorful'],
            'violence': ['peaceful', 'gentle', 'kind', 'loving'],
            'weapon': ['toy', 'tool', 'instrument', 'object'],
            'dark': ['bright', 'colorful', 'cheerful', 'sunny'],
            'evil': ['good', 'kind', 'helpful', 'friendly'],
            'monster': ['creature', 'character', 'friend', 'animal'],
            'horror': ['adventure', 'fun', 'magical', 'wonderful']
        }
    
    def _check_forbidden_words(self, prompt: str) -> List[str]:
        """Check for forbidden words in prompt"""
        found_issues = []
        words = prompt.split()
        
        for word in words:
            if word in self.forbidden_words:
                found_issues.append(f"forbidden_word:{word}")
        
        return found_issues
    
    def _check_inappropriate_patterns(self, prompt: str) -> List[str]:
        """Check for inappropriate patterns in prompt"""
        found_issues = []
        
        for pattern in self.inappropriate_patterns:
            if re.search(pattern, prompt, re.IGNORECASE):
                found_issues.append(f"inappropriate_pattern")
        
        return found_issues
    
    def _check_violence_content(self, prompt: str) -> List[str]:
        """Check for violence-related content"""
        violence_keywords = [
            'fight', 'battle', 'war', 'attack', 'destroy', 'damage',
            'hurt', 'pain', 'injury', 'wound', 'cut', 'break'
        ]
        
        found_issues = []
        for keyword in violence_keywords:
            if keyword in prompt:
                found_issues.append("violence_content")
                break
        
        return found_issues
    
    def _check_adult_themes(self, prompt: str) -> List[str]:
        """Check for adult themes"""
        adult_keywords = [
            'romantic', 'love', 'kiss', 'relationship', 'dating',
            'party', 'club', 'bar', 'drink', 'alcohol'
        ]
        
        found_issues = []
        for keyword in adult_keywords:
            if keyword in prompt:
                found_issues.append("adult_themes")
                break
        
        return found_issues
    
    def _calculate_confidence(self, prompt: str, issues: List[str]) -> float:
        """Calculate confidence score for safety assessment"""
        if not issues:
            return 0.95  # High confidence for safe content
        
        # Lower confidence based on number and severity of issues
        base_confidence = 0.9
        confidence_reduction = len(issues) * 0.1
        
        return max(0.1, base_confidence - confidence_reduction)
    
    def _get_safe_alternatives(self, prompt: str, issues: List[str]) -> List[str]:
        """Get safe alternatives for problematic prompts"""
        alternatives = []
        
        # Extract the main subject from the prompt
        words = prompt.split()
        
        for issue in issues:
            if ':' in issue:
                issue_type, issue_word = issue.split(':', 1)
                if issue_word in self.safe_alternatives:
                    alternatives.extend(self.safe_alternatives[issue_word])
        
        # Generate some generic safe alternatives
        if not alternatives:
            alternatives = [
                "Try describing a friendly animal",
                "How about a colorful flower or tree?",
                "Consider a fun playground scene",
                "Maybe a happy family activity?",
                "What about a magical fairy tale character?"
            ]
        
        return alternatives[:3]  # Return top 3 alternatives
    
    async def _log_safety_check(self, user_id: str, content: str, is_safe: bool, issues: List[str]):
        """Log safety check for monitoring and analysis"""
        try:
            log_entry = {
                "user_id": user_id,
                "content": content[:100],  # Truncate for privacy
                "is_safe": is_safe,
                "issues": issues,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            # Store in user's safety history
            history_key = f"safety:history:{user_id}"
            self.redis_client.lpush(history_key, json.dumps(log_entry))
            
            # Keep only last 100 entries per user
            self.redis_client.ltrim(history_key, 0, 99)
            
            # Store in global safety log for analysis
            global_log_key = "safety:global_log"
            self.redis_client.lpush(global_log_key, json.dumps(log_entry))
            
            # Keep only last 10000 entries globally
            self.redis_client.ltrim(global_log_key, 0, 9999)
            
        except Exception as e:
            logger.error(f"Error logging safety check: {str(e)}")