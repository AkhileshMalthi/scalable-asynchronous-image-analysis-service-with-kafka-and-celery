"""Tests for AI inference utilities."""

import pytest
from unittest.mock import patch, MagicMock
from PIL import Image


@pytest.fixture
def sample_image():
    """Create a sample test image."""
    return Image.new('RGB', (224, 224), color='green')


def test_validate_image_file_valid():
    """Test validation of valid image files."""
    from src.utils import validate_image_file
    
    is_valid, error = validate_image_file("test.jpg", 1024 * 1024)  # 1MB
    assert is_valid is True
    assert error is None
    
    is_valid, error = validate_image_file("test.png", 1024 * 1024)
    assert is_valid is True
    assert error is None


def test_validate_image_file_invalid_extension():
    """Test validation with invalid file extension."""
    from src.utils import validate_image_file
    
    is_valid, error = validate_image_file("test.txt", 1024)
    assert is_valid is False
    assert error is not None and "Invalid file type" in error


def test_validate_image_file_too_large():
    """Test validation with file that's too large."""
    from src.utils import validate_image_file
    
    # 100MB file
    is_valid, error = validate_image_file("test.jpg", 100 * 1024 * 1024)
    assert is_valid is False
    assert error is not None and "File too large" in error


def test_generate_job_id():
    """Test job ID generation."""
    from src.utils import generate_job_id
    
    job_id1 = generate_job_id()
    job_id2 = generate_job_id()
    
    # Should be unique
    assert job_id1 != job_id2
    
    # Should be valid UUIDs
    import uuid
    uuid.UUID(job_id1)
    uuid.UUID(job_id2)


def test_save_uploaded_image(tmp_path):
    """Test saving uploaded images."""
    from src.utils import save_uploaded_image
    from src.config import config
    
    # Create temporary upload directory
    config.UPLOAD_DIR = str(tmp_path / "uploads")
    
    # Create test image bytes
    img = Image.new('RGB', (100, 100), color='red')
    import io
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    file_content = img_bytes.getvalue()
    
    # Save image
    image_path = save_uploaded_image(file_content, "test.jpg", "job-123")
    
    # Verify file was created
    import os
    assert os.path.exists(image_path)
    assert "job-123.jpg" in image_path


def test_load_image(tmp_path):
    """Test loading images from disk."""
    from src.utils import load_image
    
    # Create test image
    img = Image.new('RGB', (200, 200), color='blue')
    image_path = tmp_path / "test.jpg"
    img.save(image_path)
    
    # Load image
    loaded_img = load_image(str(image_path))
    
    # Verify
    assert loaded_img.size == (200, 200)
    assert loaded_img.mode == 'RGB'


def test_load_image_invalid_path():
    """Test loading image with invalid path."""
    from src.utils import load_image
    
    with pytest.raises(ValueError, match="Failed to load image"):
        load_image("/non/existent/path.jpg")


@patch('src.utils.pipeline')
def test_get_classification_pipeline(mock_pipeline):
    """Test getting classification pipeline with caching."""
    from src.utils import get_classification_pipeline, _pipeline_cache
    
    # Clear cache
    _pipeline_cache.clear()
    
    # Mock pipeline
    mock_pipeline_instance = MagicMock()
    mock_pipeline.return_value = mock_pipeline_instance
    
    # First call - should create pipeline
    result1 = get_classification_pipeline()
    assert mock_pipeline.call_count == 1
    assert mock_pipeline.call_args[0][0] == "image-classification"
    
    # Second call - should use cache
    result2 = get_classification_pipeline()
    assert result1 == result2
    assert mock_pipeline.call_count == 1  # Should not be called again


@patch('src.utils.pipeline')
def test_get_object_detection_pipeline(mock_pipeline):
    """Test getting object detection pipeline with caching."""
    from src.utils import get_object_detection_pipeline, _pipeline_cache
    
    # Clear cache
    _pipeline_cache.clear()
    
    # Mock pipeline
    mock_pipeline_instance = MagicMock()
    mock_pipeline.return_value = mock_pipeline_instance
    
    # First call - should create pipeline
    result1 = get_object_detection_pipeline()
    assert mock_pipeline.call_count == 1
    assert mock_pipeline.call_args[0][0] == "object-detection"
    
    # Second call - should use cache
    result2 = get_object_detection_pipeline()
    assert result1 == result2
    assert mock_pipeline.call_count == 1  # Should not be called again


@patch('src.utils.get_classification_pipeline')
def test_perform_classification_mock(mock_get_pipeline, sample_image):
    """Test classification with mocked pipeline."""
    from src.utils import perform_classification
    
    # Mock pipeline
    mock_classifier = MagicMock()
    mock_classifier.return_value = [
        {'label': 'dog', 'score': 0.92},
        {'label': 'cat', 'score': 0.05},
        {'label': 'bird', 'score': 0.02},
        {'label': 'fish', 'score': 0.01},
        {'label': 'horse', 'score': 0.005}
    ]
    mock_get_pipeline.return_value = mock_classifier
    
    # Execute
    result = perform_classification(sample_image)
    
    # Verify
    assert result['analysis_type'] == 'classification'
    assert 'predictions' in result
    assert len(result['predictions']) == 5
    assert result['predictions'][0]['label'] == 'dog'
    assert result['predictions'][0]['score'] == 0.92
    assert all('label' in pred and 'score' in pred for pred in result['predictions'])


@patch('src.utils.get_object_detection_pipeline')
def test_perform_object_detection_mock(mock_get_pipeline, sample_image):
    """Test object detection with mocked pipeline."""
    from src.utils import perform_object_detection
    
    # Mock pipeline
    mock_detector = MagicMock()
    mock_detector.return_value = [
        {
            'label': 'person',
            'score': 0.95,
            'box': {'xmin': 10.0, 'ymin': 20.0, 'xmax': 100.0, 'ymax': 200.0}
        },
        {
            'label': 'car',
            'score': 0.88,
            'box': {'xmin': 50.0, 'ymin': 60.0, 'xmax': 150.0, 'ymax': 160.0}
        }
    ]
    mock_get_pipeline.return_value = mock_detector
    
    # Execute
    result = perform_object_detection(sample_image)
    
    # Verify
    assert result['analysis_type'] == 'object_detection'
    assert 'detections' in result
    assert 'count' in result
    assert result['count'] == 2
    assert result['detections'][0]['label'] == 'person'
    assert result['detections'][0]['score'] == 0.95
    assert all('label' in det and 'score' in det and 'box' in det for det in result['detections'])


def test_perform_ai_analysis_invalid_type(tmp_path):
    """Test AI analysis with invalid analysis type."""
    from src.utils import perform_ai_analysis
    
    # Create test image
    img = Image.new('RGB', (224, 224), color='yellow')
    image_path = tmp_path / "test.jpg"
    img.save(image_path)
    
    # Should raise ValueError for unknown type
    with pytest.raises(ValueError, match="Unknown analysis type"):
        perform_ai_analysis(str(image_path), 'invalid_type')  # type: ignore


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
