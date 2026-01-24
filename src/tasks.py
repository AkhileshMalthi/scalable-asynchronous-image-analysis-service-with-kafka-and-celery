"""Celery tasks for image analysis processing."""

import json
import logging
from typing import Literal
from celery import Task
from celery.exceptions import Retry
from kafka import KafkaConsumer
from sqlmodel import Session
from src.worker import celery_app
from src.config import config
from src.db import engine, update_job_status
from src.models import JobStatus
from src.utils import perform_ai_analysis

logger = logging.getLogger(__name__)


class CallbackTask(Task):
    """Base task with callbacks for job status updates."""
    
    def on_success(self, retval, task_id, args, kwargs):
        """Success callback."""
        logger.info(f"Task {task_id} completed successfully")
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Failure callback."""
        logger.error(f"Task {task_id} failed: {str(exc)}")


@celery_app.task(
    name='image_processor.process_image_task',  # Explicit task name for Kafka consumer
    bind=True,
    base=CallbackTask,
    max_retries=config.CELERY_TASK_MAX_RETRIES,
    default_retry_delay=config.CELERY_TASK_DEFAULT_RETRY_DELAY,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True
)
def process_image_task(
    self,
    job_id: str,
    image_path: str,
    analysis_type: Literal['classification', 'object_detection']
):
    """
    Celery task to process an image with AI analysis.
    
    Args:
        job_id: Unique job identifier
        image_path: Path to the image file
        analysis_type: Type of analysis to perform
    """
    logger.info(f"Processing job {job_id} - Analysis type: {analysis_type}")
    
    with Session(engine) as session:
        try:
            # Update status to PROCESSING
            update_job_status(session, job_id, JobStatus.PROCESSING)
            
            # Perform AI analysis
            results = perform_ai_analysis(image_path, analysis_type)
            
            # Convert results to JSON string for storage
            results_json = json.dumps(results)
            
            # Update status to COMPLETED with results
            update_job_status(
                session,
                job_id,
                JobStatus.COMPLETED,
                results=results_json
            )
            
            logger.info(f"Job {job_id} completed successfully")
            return results
            
        except ValueError as e:
            # Permanent failure (e.g., invalid image, model error)
            error_msg = f"Permanent error: {str(e)}"
            logger.error(f"Job {job_id} failed permanently: {error_msg}")
            
            update_job_status(
                session,
                job_id,
                JobStatus.FAILED,
                error_message=error_msg
            )
            
            raise
            
        except Exception as e:
            # Transient error: Temporary/recoverable error (network timeout, service down) that might succeed on retry
            error_msg = f"Transient error: {str(e)}"
            logger.warning(f"Job {job_id} encountered transient error: {error_msg}")
            
            if self.request.retries < self.max_retries:
                logger.info(f"Retrying job {job_id} (attempt {self.request.retries + 1}/{self.max_retries})")
                raise self.retry(exc=e)
            else:
                # Max retries exceeded
                logger.error(f"Job {job_id} failed after {self.max_retries} retries")
                update_job_status(
                    session,
                    job_id,
                    JobStatus.FAILED,
                    error_message=f"Max retries exceeded: {error_msg}"
                )
                raise


def start_kafka_consumer():
    """
    Start Kafka consumer to listen for job messages and trigger Celery tasks.
    This function should be run as a separate process.
    
    Architecture: Celery doesn't natively support Kafka as a broker (only Redis/RabbitMQ).
    Our hybrid approach:
      1. FastAPI → Kafka (message durability, high throughput, multiple consumers)
      2. KafkaConsumer (this process) → reads from Kafka → triggers Celery tasks
      3. Celery uses Redis for task queue and result backend
    
    This gives us Kafka's reliability + Celery's retry/monitoring/distributed task features.
    """
    logger.info(f"Starting Kafka consumer - Topic: {config.KAFKA_TOPIC}")
    
    consumer = KafkaConsumer(
        config.KAFKA_TOPIC,
        bootstrap_servers=config.KAFKA_BOOTSTRAP_SERVERS,
        value_deserializer=lambda m: json.loads(m.decode('utf-8')),
        auto_offset_reset='earliest',
        enable_auto_commit=True,
        group_id='image-analysis-workers',
        api_version=(0, 10, 1),
        # Heartbeat and session configuration to prevent timeouts during idle periods
        session_timeout_ms=30000,       # 30 seconds before considering consumer dead
        heartbeat_interval_ms=10000,    # Send heartbeat every 10 seconds
        max_poll_interval_ms=300000,    # 5 minutes allowed for long-running AI inference
        connections_max_idle_ms=540000, # Keep connections open for 9 minutes when idle
    )
    
    logger.info("Kafka consumer started, waiting for messages...")
    
    try:
        for message in consumer:
            try:
                job_data = message.value
                logger.info(f"Received message: {job_data}")
                
                # Trigger Celery task
                # Note: .delay() is added dynamically by Celery decorator at runtime (IDE can't detect it)
                process_image_task.delay(  # type: ignore[attr-defined]
                    job_data['job_id'],
                    job_data['image_path'],
                    job_data['analysis_type']
                )
                
                logger.info(f"Celery task triggered for job {job_data['job_id']}")
                
            except Exception as e:
                logger.error(f"Error processing Kafka message: {str(e)}")
                continue
                
    except KeyboardInterrupt:
        logger.info("Kafka consumer stopped by user")
    finally:
        consumer.close()
        logger.info("Kafka consumer closed")


if __name__ == '__main__':
    # Run Kafka consumer when this module is executed directly
    start_kafka_consumer()
