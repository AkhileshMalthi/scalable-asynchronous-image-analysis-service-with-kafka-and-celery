from sqlmodel import SQLModel, Field
from datetime import datetime, timezone
from typing import Optional
from enum import Enum


class JobStatus(str, Enum):
    """Job status enumeration for type-safe status management."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class Job(SQLModel, table=True):
    job_id: str = Field(primary_key=True)
    status: str = Field(default=JobStatus.PENDING.value)
    analysis_type: str
    image_path: str
    created_at: datetime = Field(default_factory=lambda : datetime.now(timezone.utc))
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column_kwargs={"onupdate": lambda: datetime.now(timezone.utc)},
    )
    results: Optional[str] = Field(default=None)
    error_message: Optional[str] = Field(default=None)