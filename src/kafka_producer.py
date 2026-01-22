"""Kafka producer for publishing job messages."""

import json
import logging
from kafka import KafkaProducer
from typing import Literal, Optional
from src.config import config

logger = logging.getLogger(__name__)


class ImageAnalysisProducer:
    """Kafka producer for image analysis jobs."""
    
    def __init__(self):
        """Initialize Kafka producer."""
        self.producer: Optional[KafkaProducer] = None
        self._initialize_producer()
    
    def _initialize_producer(self):
        """Initialize the Kafka producer with retry logic."""
        try:
            self.producer = KafkaProducer(
                bootstrap_servers=config.KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                acks='all',  # Wait for all replicas to acknowledge
                retries=3,
                max_in_flight_requests_per_connection=1,
                request_timeout_ms=30000,
                api_version=(0, 10, 1)
            )
            logger.info(f"Kafka producer initialized with servers: {config.KAFKA_BOOTSTRAP_SERVERS}")
        except Exception as e:
            logger.error(f"Failed to initialize Kafka producer: {str(e)}")
            raise
    
    def send_job_message(
        self,
        job_id: str,
        image_path: str,
        analysis_type: Literal['classification', 'object_detection']
    ):
        """
        Send a job message to Kafka topic.
        
        Args:
            job_id: Unique job identifier
            image_path: Path to the uploaded image
            analysis_type: Type of analysis to perform
        """
        if not self.producer:
            self._initialize_producer()
        
        if not self.producer:
            raise RuntimeError("Kafka producer is not initialized")
        
        message = {
            'job_id': job_id,
            'image_path': image_path,
            'analysis_type': analysis_type
        }
        
        try:
            future = self.producer.send(config.KAFKA_TOPIC, value=message)
            # Block until message is sent or timeout
            record_metadata = future.get(timeout=10)
            
            logger.info(
                f"Message sent successfully - Topic: {record_metadata.topic}, "
                f"Partition: {record_metadata.partition}, "
                f"Offset: {record_metadata.offset}"
            )
        except Exception as e:
            logger.error(f"Failed to send message to Kafka: {str(e)}")
            raise
    
    def close(self):
        """Close the Kafka producer."""
        if self.producer:
            self.producer.close()
            logger.info("Kafka producer closed")


# Application-level producer instance (initialized once at startup)
_producer_instance: Optional[ImageAnalysisProducer] = None


def initialize_kafka_producer():
    """Initialize the global Kafka producer at application startup."""
    global _producer_instance
    if _producer_instance is None:
        _producer_instance = ImageAnalysisProducer()
        logger.info("Global Kafka producer initialized")


def shutdown_kafka_producer():
    """Shutdown the global Kafka producer at application shutdown."""
    global _producer_instance
    if _producer_instance:
        _producer_instance.close()
        _producer_instance = None
        logger.info("Global Kafka producer shutdown")


def get_kafka_producer() -> ImageAnalysisProducer:
    """FastAPI dependency that provides the Kafka producer instance."""
    if _producer_instance is None:
        raise RuntimeError("Kafka producer not initialized. Call initialize_kafka_producer() at startup.")
    return _producer_instance
