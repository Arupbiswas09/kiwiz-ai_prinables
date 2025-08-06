"""
Configuration settings for Kiwiz Backend
"""

import os
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""
    
    # API Settings
    HOST: str = Field(default="0.0.0.0", env="HOST")
    PORT: int = Field(default=8000, env="PORT")
    DEBUG: bool = Field(default=False, env="DEBUG")
    
    # CORS Settings
    ALLOWED_ORIGINS: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173", "http://localhost:8081", "http://localhost:8083", "https://deepikadubey.github.io"],
        env="ALLOWED_ORIGINS"
    )
    
    # Redis Settings
    REDIS_URL: str = Field(default="redis://localhost:6379/0", env="REDIS_URL")
    
    # ComfyUI Settings
    COMFYUI_WS_URL: str = Field(default="ws://localhost:8189/ws", env="COMFYUI_WS_URL")
    COMFYUI_API_URL: str = Field(default="http://localhost:8189", env="COMFYUI_API_URL")
    
    # Job Settings
    MAX_CONCURRENT_JOBS: int = Field(default=6, env="MAX_CONCURRENT_JOBS")
    JOB_TIMEOUT: int = Field(default=300, env="JOB_TIMEOUT")  # 5 minutes
    RETRY_ATTEMPTS: int = Field(default=3, env="RETRY_ATTEMPTS")
    
    # File Storage Settings
    OUTPUT_DIR: str = Field(default="./generated_images", env="OUTPUT_DIR")
    TEMP_DIR: str = Field(default="./temp", env="TEMP_DIR")
    MAX_FILE_SIZE: int = Field(default=10 * 1024 * 1024, env="MAX_FILE_SIZE")  # 10MB
    
    # Rate Limiting
    RATE_LIMIT_WINDOW: int = Field(default=3600, env="RATE_LIMIT_WINDOW")  # 1 hour
    RATE_LIMIT_MAX_REQUESTS: int = Field(default=100, env="RATE_LIMIT_MAX_REQUESTS")
    
    # Logging
    LOG_LEVEL: str = Field(default="INFO", env="LOG_LEVEL")
    LOG_FILE: str = Field(default="kiwiz_backend.log", env="LOG_FILE")
    
    # Security
    SECRET_KEY: str = Field(default="your-secret-key-change-in-production", env="SECRET_KEY")
    
    # ComfyUI Workflow Templates
    COLORING_WORKFLOW: str = Field(default="coloring_workflow.json", env="COLORING_WORKFLOW")
    TRACING_WORKFLOW: str = Field(default="tracing_workflow.json", env="TRACING_WORKFLOW")
    DRAWING_WORKFLOW: str = Field(default="drawing_workflow.json", env="DRAWING_WORKFLOW")
    
    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True
    }
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Ensure directories exist
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        os.makedirs(self.TEMP_DIR, exist_ok=True)
    
    @property
    def redis_config(self) -> dict:
        """Get Redis configuration"""
        return {
            "url": self.REDIS_URL,
            "decode_responses": True,
            "socket_connect_timeout": 5,
            "socket_timeout": 5,
            "retry_on_timeout": True
        }
    
    @property
    def comfyui_config(self) -> dict:
        """Get ComfyUI configuration"""
        return {
            "ws_url": self.COMFYUI_WS_URL,
            "api_url": self.COMFYUI_API_URL,
            "timeout": 30,
            "max_retries": 3
        }


# Global settings instance
settings = Settings()