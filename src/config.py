"""Configuration management for the image analysis service."""

import os
from typing import Literal


class Config:
    """Application configuration loaded from environment variables."""
    
    # Kafka Configuration
    KAFKA_BOOTSTRAP_SERVERS: str = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
    KAFKA_TOPIC: str = os.getenv('KAFKA_TOPIC', 'image-analysis-jobs')
    
    # Redis Configuration
    REDIS_BROKER_URL: str = os.getenv('REDIS_BROKER_URL', 'redis://localhost:6379/0')
    REDIS_BACKEND_URL: str = os.getenv('REDIS_BACKEND_URL', 'redis://localhost:6379/0')
    
    # Database Configuration
    DATABASE_URL: str = os.getenv('DATABASE_URL', 'sqlite:///./data/jobs.db')
    
    # Upload Configuration
    UPLOAD_DIR: str = os.getenv('UPLOAD_DIR', './data/uploads')
    MAX_FILE_SIZE: int = int(os.getenv('MAX_FILE_SIZE', str(10 * 1024 * 1024)))  # 10MB
    ALLOWED_EXTENSIONS: set = {'.jpg', '.jpeg', '.png'}
    
    # HuggingFace Configuration
    HUGGINGFACE_AUTH_TOKEN: str | None = os.getenv('HUGGINGFACE_AUTH_TOKEN')
    
    # Model Configuration
    CLASSIFICATION_MODEL: str = os.getenv('CLASSIFICATION_MODEL', 'google/vit-base-patch16-224')
    OBJECT_DETECTION_MODEL: str = os.getenv('OBJECT_DETECTION_MODEL', 'facebook/detr-resnet-50')
    
    # Celery Configuration
    CELERY_TASK_MAX_RETRIES: int = int(os.getenv('CELERY_TASK_MAX_RETRIES', '3'))
    CELERY_TASK_DEFAULT_RETRY_DELAY: int = int(os.getenv('CELERY_TASK_DEFAULT_RETRY_DELAY', '60'))
    
    @classmethod
    def ensure_directories(cls):
        """Ensure required directories exist."""
        os.makedirs(cls.UPLOAD_DIR, exist_ok=True)
        os.makedirs(os.path.dirname(cls.DATABASE_URL.replace('sqlite:///', '')), exist_ok=True)


config = Config()
