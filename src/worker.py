"""Celery worker configuration and initialization."""

import logging
from celery import Celery
from src.config import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Initialize Celery app
celery_app = Celery(
    'image_processor',
    broker=config.REDIS_BROKER_URL,
    backend=config.REDIS_BACKEND_URL,
    include=['src.tasks']  # Import tasks module
)

# Configure Celery
celery_app.conf.update(
    # Serialization settings - use JSON for compatibility and readability
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    
    # Timezone settings - use UTC for consistency across distributed systems
    timezone='UTC',
    enable_utc=True,
    
    # Task tracking and execution settings
    task_track_started=True,
    task_time_limit=900,  # 15 minutes hard limit (increased for large model downloads)
    task_soft_time_limit=840,  # 14 minutes soft limit (allows graceful handling)
    
    # Worker performance settings
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
)

logger.info("Celery worker initialized")
