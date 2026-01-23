"""Pydantic models for request/response schemas."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class JobResponse(BaseModel):
    """Response model for job-related endpoints."""
    job_id: str
    status: Literal['PENDING', 'PROCESSING', 'COMPLETED', 'FAILED']
    message: str
    results: dict | None = None
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ImageUploadResponse(JobResponse):
    """Response model specifically for image upload endpoint."""
    pass


class KafkaMessage(BaseModel):
    """Model for Kafka messages."""
    job_id: str
    image_path: str
    analysis_type: Literal['classification', 'object_detection']
