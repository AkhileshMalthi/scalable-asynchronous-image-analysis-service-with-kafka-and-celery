"""FastAPI application for asynchronous image analysis service."""

import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, Depends
from fastapi.responses import JSONResponse
from starlette.requests import Request
from typing import Literal, cast
from sqlmodel import Session
from src.config import config
from src.db import engine, create_db_and_tables, get_job
from src.kafka_producer import (
    get_kafka_producer,
    initialize_kafka_producer,
    shutdown_kafka_producer,
    ImageAnalysisProducer
)
from src.utils import generate_job_id, validate_image_file, save_uploaded_image
from src.models import JobStatus
from src.models.schemas import JobResponse
from src.db import create_job as db_create_job
from src.db import update_job_status as db_update_job_status

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events for FastAPI application."""
    # Startup
    logger.info("Starting up application...")
    config.ensure_directories()
    create_db_and_tables()
    logger.info("Database initialized")
    initialize_kafka_producer()
    logger.info("Kafka producer initialized")
    yield
    # Shutdown
    logger.info("Shutting down application...")
    shutdown_kafka_producer()
    logger.info("Kafka producer shutdown complete")

app = FastAPI(
    title="Asynchronous Image Analysis Service",
    description="Scalable image analysis service using Kafka and Celery",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Asynchronous Image Analysis Service",
        "version": "1.0.0",
        "endpoints": {
            "upload": "/upload-image",
            "status": "/job-status/{job_id}"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.post("/upload-image", response_model=JobResponse, status_code=202)
async def upload_image_for_analysis(
    file: UploadFile = File(..., description="Image file (JPEG/PNG)"),
    analysis_type: Literal["classification", "object_detection"] = Form("classification"),
    producer: ImageAnalysisProducer = Depends(get_kafka_producer)
):
    """
    Upload an image for analysis.
    
    Accepts an image file, validates it, creates a job, and publishes
    a message to Kafka for asynchronous processing.
    
    Args:
        file: Uploaded image file (JPEG/PNG)
        analysis_type: Type of analysis to perform (classification or object_detection)
        producer: Kafka producer (injected dependency)
        
    Returns:
        JobResponse with job_id and status
    """
    try:
        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        
        # Validate filename
        if not file.filename:
            raise HTTPException(status_code=400, detail="Filename is required")
        
        # Validate file
        is_valid, error_message = validate_image_file(file.filename, file_size)
        if not is_valid:
            raise HTTPException(status_code=400, detail=error_message)
        
        # Generate unique job ID
        job_id = generate_job_id()
        
        # Save image
        image_path = save_uploaded_image(file_content, file.filename, job_id)
        logger.info(f"Image saved: {image_path}")
        
        # Create job in database
        with Session(engine) as session:
            job = db_create_job(session, job_id, analysis_type, image_path)
        
            logger.info(f"Job created in database: {job_id}")
            
            # Publish message to Kafka
            try:
                producer.send_job_message(job_id, image_path, analysis_type)
                logger.info(f"Message sent to Kafka for job: {job_id}")
            except Exception as e:
                logger.error(f"Failed to send message to Kafka: {str(e)}", exc_info=True)
                # Update job status to failed since we couldn't queue it
                db_update_job_status(session, job_id, JobStatus.FAILED, error_message="Failed to queue job for processing")
                raise HTTPException(
                    status_code=500,
                    detail="Failed to queue job for processing"
                )
            
            return JobResponse(
                job_id=job.job_id,
                status=cast(Literal['pending', 'processing', 'completed', 'failed'], job.status),
                message="Image uploaded successfully and queued for analysis",
                created_at=job.created_at,  # Real timestamp from DB
                updated_at=job.updated_at   # Real timestamp from DB
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in upload_image: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to process image upload" 
        )


@app.get("/job-status/{job_id}", response_model=JobResponse)
async def get_job_status(job_id: str):
    """
    Get the status and results of an image analysis job.
    
    Args:
        job_id: Unique job identifier
        
    Returns:
        JobResponse with current status and results (if completed)
    """
    with Session(engine) as session:
        job = get_job(session, job_id)
        
        if not job:
            raise HTTPException(
                status_code=404,
                detail=f"Job {job_id} not found"
            )
        
        # Parse results if available
        results = None
        if job.results:
            try:
                results = json.loads(job.results)
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse results for job {job_id}")
        
        return JobResponse(
            job_id=job.job_id,
            status=cast(Literal['pending', 'processing', 'completed', 'failed'], job.status),
            message=f"Job is {job.status}",
            results=results,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at
        )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
