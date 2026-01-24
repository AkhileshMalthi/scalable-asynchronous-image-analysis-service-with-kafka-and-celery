"""Utility functions for image handling and AI model operations."""

import os
import uuid
import logging
import time
from pathlib import Path
from PIL import Image
from typing import Literal, TypedDict
from transformers import pipeline
from src.config import config

logger = logging.getLogger(__name__)


# Type definitions for AI analysis results
class BoundingBox(TypedDict):
    """Bounding box coordinates for object detection."""
    xmin: float
    ymin: float
    xmax: float
    ymax: float


class ClassificationPrediction(TypedDict):
    """Single classification prediction result."""
    label: str
    score: float


class ObjectDetection(TypedDict):
    """Single object detection result."""
    label: str
    score: float
    box: BoundingBox


class ClassificationResult(TypedDict):
    """Result structure for image classification."""
    analysis_type: Literal['classification']
    predictions: list[ClassificationPrediction]


class ObjectDetectionResult(TypedDict):
    """Result structure for object detection."""
    analysis_type: Literal['object_detection']
    detections: list[ObjectDetection]
    count: int


# Global pipeline cache to avoid reloading models
_pipeline_cache = {}


def generate_job_id() -> str:
    """Generate a unique job ID."""
    return str(uuid.uuid4())


def validate_image_file(filename: str, file_size: int) -> tuple[bool, str | None]:
    """
    Validate uploaded image file.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    # Check file extension
    file_ext = Path(filename).suffix.lower()
    if file_ext not in config.ALLOWED_EXTENSIONS:
        return False, f"Invalid file type. Allowed types: {', '.join(config.ALLOWED_EXTENSIONS)}"
    
    # Check file size
    if file_size > config.MAX_FILE_SIZE:
        max_mb = config.MAX_FILE_SIZE / (1024 * 1024)
        return False, f"File too large. Maximum size: {max_mb:.1f}MB"
    
    return True, None


def save_uploaded_image(file_content: bytes, filename: str, job_id: str) -> str:
    """
    Save uploaded image to disk.
    
    Returns:
        Path to saved image
    """
    file_ext = Path(filename).suffix.lower()
    image_filename = f"{job_id}{file_ext}"
    image_path = os.path.join(config.UPLOAD_DIR, image_filename)
    
    # Ensure upload directory exists
    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    
    # Save file
    with open(image_path, 'wb') as f:
        f.write(file_content)
    
    return image_path


def load_image(image_path: str) -> Image.Image:
    """
    Load image from path.
    
    Args:
        image_path: Path to image file
        
    Returns:
        PIL Image object
    """
    try:
        image = Image.open(image_path).convert('RGB')
        return image
    except Exception as e:
        raise ValueError(f"Failed to load image: {str(e)}")


def get_classification_pipeline():
    """
    Get or create the image classification pipeline.
    Uses caching to avoid reloading.
    """
    cache_key = 'classification'
    
    if cache_key not in _pipeline_cache:
        logger.info(f"Loading classification model: {config.CLASSIFICATION_MODEL}")
        start_time = time.time()
        
        _pipeline_cache[cache_key] = pipeline(
            "image-classification",
            model=config.CLASSIFICATION_MODEL,
            token=config.HUGGINGFACE_AUTH_TOKEN
        )
        
        elapsed = time.time() - start_time
        logger.info(f"Classification model loaded successfully in {elapsed:.2f}s")
    
    return _pipeline_cache[cache_key]


def get_object_detection_pipeline():
    """
    Get or create the object detection pipeline.
    Uses caching to avoid reloading.
    """
    cache_key = 'object_detection'
    
    if cache_key not in _pipeline_cache:
        logger.info(f"Loading object detection model: {config.OBJECT_DETECTION_MODEL}")
        start_time = time.time()
        
        _pipeline_cache[cache_key] = pipeline(
            "object-detection",
            model=config.OBJECT_DETECTION_MODEL,
            token=config.HUGGINGFACE_AUTH_TOKEN
        )
        
        elapsed = time.time() - start_time
        logger.info(f"Object detection model loaded successfully in {elapsed:.2f}s")
    
    return _pipeline_cache[cache_key]


def perform_classification(image: Image.Image) -> ClassificationResult:
    """
    Perform image classification.
    
    Args:
        image: PIL Image object
        
    Returns:
        ClassificationResult with top-k predictions
    """
    classifier = get_classification_pipeline()
    
    # Pipeline handles everything: preprocessing, inference, and post-processing
    results = classifier(image, top_k=5)
    
    # Format results
    predictions: list[ClassificationPrediction] = [
        ClassificationPrediction(
            label=result['label'],
            score=round(result['score'], 4)
        )
        for result in results
    ]
    
    return ClassificationResult(
        analysis_type='classification',
        predictions=predictions
    )


def perform_object_detection(image: Image.Image) -> ObjectDetectionResult:
    """
    Perform object detection.
    
    Args:
        image: PIL Image object
        
    Returns:
        ObjectDetectionResult with detected objects and bounding boxes
    """
    detector = get_object_detection_pipeline()
    
    # Pipeline handles everything: preprocessing, inference, and post-processing
    results = detector(image, threshold=0.5)
    
    # Format results
    detections: list[ObjectDetection] = [
        ObjectDetection(
            label=result['label'],
            score=round(result['score'], 4),
            box=BoundingBox(
                xmin=round(result['box']['xmin'], 2),
                ymin=round(result['box']['ymin'], 2),
                xmax=round(result['box']['xmax'], 2),
                ymax=round(result['box']['ymax'], 2)
            )
        )
        for result in results
    ]
    
    return ObjectDetectionResult(
        analysis_type='object_detection',
        detections=detections,
        count=len(detections)
    )


def perform_ai_analysis(
    image_path: str,
    analysis_type: Literal['classification', 'object_detection']
) -> ClassificationResult | ObjectDetectionResult:
    """
    Perform AI analysis on an image.
    
    Args:
        image_path: Path to image file
        analysis_type: Type of analysis to perform
        
    Returns:
        ClassificationResult or ObjectDetectionResult depending on analysis_type
    """
    # Load image
    image = load_image(image_path)
    
    # Perform analysis based on type
    if analysis_type == 'classification':
        return perform_classification(image)
    elif analysis_type == 'object_detection':
        return perform_object_detection(image)
    else:
        raise ValueError(f"Unknown analysis type: {analysis_type}")
