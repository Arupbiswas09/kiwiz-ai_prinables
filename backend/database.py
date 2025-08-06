"""
Database configuration and models for Kiwiz Backend
"""

import os
from datetime import datetime
from typing import Optional, List
from sqlalchemy import create_engine, Column, String, Integer, Boolean, DateTime, Text, Float, ForeignKey, Table
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid

from utils.config import settings

# Database URL
DATABASE_URL = getattr(settings, 'DATABASE_URL', 'sqlite:///./kiwiz.db')

# Create engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class
Base = declarative_base()

# Association table for user likes
user_likes = Table(
    'user_likes',
    Base.metadata,
    Column('user_id', String, ForeignKey('users.id'), primary_key=True),
    Column('gallery_item_id', String, ForeignKey('gallery_items.id'), primary_key=True),
    Column('created_at', DateTime, default=datetime.utcnow)
)

class UserDB(Base):
    """User database model"""
    __tablename__ = "users"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    age = Column(Integer, nullable=True)
    parent_email = Column(String, nullable=True)
    role = Column(String, default="free")  # free, premium, admin
    subscription_status = Column(String, default="inactive")  # active, inactive, cancelled, expired
    is_active = Column(Boolean, default=True)
    generation_count = Column(Integer, default=0)
    monthly_generation_limit = Column(Integer, default=10)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)
    
    # Relationships
    gallery_items = relationship("GalleryItemDB", back_populates="creator")
    uploads = relationship("UploadDB", back_populates="user")
    interactions = relationship("ContentInteractionDB", back_populates="user")
    reports = relationship("ContentReportDB", back_populates="user")
    liked_items = relationship("GalleryItemDB", secondary=user_likes, back_populates="liked_by")

class GalleryItemDB(Base):
    """Gallery item database model"""
    __tablename__ = "gallery_items"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    image_url = Column(String, nullable=False)
    thumbnail_url = Column(String, nullable=False)
    generation_type = Column(String, nullable=False)  # coloring, tracing, drawing
    category = Column(String, nullable=False)
    difficulty = Column(String, nullable=False)  # easy, medium, hard
    tags = Column(Text, nullable=True)  # JSON string of tags
    is_featured = Column(Boolean, default=False)
    is_premium = Column(Boolean, default=False)
    is_public = Column(Boolean, default=True)
    download_count = Column(Integer, default=0)
    like_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    prompt_used = Column(Text, nullable=True)
    
    # Relationships
    creator = relationship("UserDB", back_populates="gallery_items")
    interactions = relationship("ContentInteractionDB", back_populates="gallery_item")
    reports = relationship("ContentReportDB", back_populates="gallery_item")
    liked_by = relationship("UserDB", secondary=user_likes, back_populates="liked_items")

class UploadDB(Base):
    """Upload database model"""
    __tablename__ = "uploads"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    file_path = Column(String, nullable=False)
    original_filename = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False)
    file_type = Column(String, nullable=False)
    mime_type = Column(String, nullable=False)
    status = Column(String, default="uploaded")  # uploaded, processing, completed, failed
    description = Column(Text, nullable=True)
    convert_to_type = Column(String, nullable=True)
    processed_file_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("UserDB", back_populates="uploads")

class JobDB(Base):
    """Job database model for tracking generation jobs"""
    __tablename__ = "jobs"
    
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)
    status = Column(String, nullable=False)  # queued, processing, completed, failed
    generation_type = Column(String, nullable=False)
    prompt = Column(Text, nullable=False)
    batch_size = Column(Integer, default=1)
    priority = Column(String, default="normal")
    progress = Column(Integer, default=0)
    completed_images = Column(Integer, default=0)
    result_paths = Column(Text, nullable=True)  # JSON string of file paths
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)

class ContentInteractionDB(Base):
    """Content interaction database model"""
    __tablename__ = "content_interactions"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    gallery_item_id = Column(String, ForeignKey("gallery_items.id"), nullable=False)
    action = Column(String, nullable=False)  # like, download, share, report
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("UserDB", back_populates="interactions")
    gallery_item = relationship("GalleryItemDB", back_populates="interactions")

class ContentReportDB(Base):
    """Content report database model"""
    __tablename__ = "content_reports"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    gallery_item_id = Column(String, ForeignKey("gallery_items.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    reason = Column(String, nullable=False)  # inappropriate, copyright, spam, other
    description = Column(Text, nullable=True)
    status = Column(String, default="pending")  # pending, reviewed, resolved, dismissed
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("UserDB", back_populates="reports")
    gallery_item = relationship("GalleryItemDB", back_populates="reports")

class PasswordResetTokenDB(Base):
    """Password reset token database model"""
    __tablename__ = "password_reset_tokens"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    token = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

# Database dependency
def get_db() -> Session:
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Create tables
def create_tables():
    """Create all database tables"""
    Base.metadata.create_all(bind=engine)

# Initialize database
def init_db():
    """Initialize database with default data"""
    create_tables()
    
    # Create default admin user if not exists
    db = SessionLocal()
    try:
        admin_user = db.query(UserDB).filter(UserDB.email == "admin@kiwiz.com").first()
        if not admin_user:
            from models.user import User
            admin_user = UserDB(
                email="admin@kiwiz.com",
                hashed_password=User.hash_password("admin123"),
                full_name="Admin User",
                role="admin",
                subscription_status="active",
                monthly_generation_limit=1000
            )
            db.add(admin_user)
            db.commit()
            print("✅ Default admin user created: admin@kiwiz.com / admin123")
    finally:
        db.close()