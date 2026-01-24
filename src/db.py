from sqlmodel import Session, SQLModel, create_engine, select
from src.models import Job, JobStatus
from typing import Optional
from datetime import datetime, timezone
from src.config import config

# Create engine (connection to database)
engine = create_engine(config.DATABASE_URL, echo=False)  # echo=True for debugging


def create_db_and_tables():
    """Initialize database and create tables"""
    SQLModel.metadata.create_all(engine)


def get_session():
    """Yields a database session, automatically closes after use"""
    with Session(engine) as session:
        yield session


def create_job(session: Session, job_id: str, analysis_type: str, image_path: str) -> Job:
    """Create a new job record"""
    job = Job(job_id=job_id, analysis_type=analysis_type, image_path=image_path)
    session.add(job)
    session.commit()
    session.refresh(job)  # Reload from DB to ensure consistency
    return job


def get_job(session: Session, job_id: str) -> Optional[Job]:
    """Retrieve a job by ID"""
    job = session.get(Job, job_id)
    return job


def update_job_status(
    session: Session,
    job_id: str,
    status: JobStatus,
    results: Optional[str] = None,
    error_message: Optional[str] = None
) -> Optional[Job]:
    """Update job status and optionally results/error message"""
    job = session.get(Job, job_id)

    if not job:
        return None

    job.status = status.value
    job.updated_at = datetime.now(timezone.utc)  # Explicitly update timestamp
    if results:
        job.results = results
    if error_message:
        job.error_message = error_message

    session.add(job)
    session.commit()
    session.refresh(job)

    return job

