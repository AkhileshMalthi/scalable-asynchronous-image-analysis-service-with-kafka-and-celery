"""Unit tests for Celery tasks."""

import pytest
from unittest.mock import patch, MagicMock
from src.tasks import process_image_task
from src.models import JobStatus
from PIL import Image
import io


@pytest.fixture
def sample_image_path(tmp_path):
    """Create a sample image file for testing."""
    img = Image.new('RGB', (224, 224), color='blue')
    image_path = tmp_path / "test_image.jpg"
    img.save(image_path)
    return str(image_path)


@patch('src.tasks.Session')
@patch('src.tasks.perform_ai_analysis')
@patch('src.tasks.update_job_status')
def test_process_image_task_classification_success(
    mock_update_status,
    mock_perform_analysis,
    mock_session,
    sample_image_path
):
    """Test successful image classification task."""
    # Mock analysis results
    mock_perform_analysis.return_value = {
        'analysis_type': 'classification',
        'predictions': [
            {'label': 'dog', 'score': 0.92},
            {'label': 'cat', 'score': 0.05}
        ]
    }
    
    # Mock session
    mock_session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_instance
    
    # Create mock self for bound task
    mock_self = MagicMock()
    mock_self.request.retries = 0
    mock_self.max_retries = 3
    
    # Execute task
    result = process_image_task(
        mock_self,
        job_id='test-job-123',
        image_path=sample_image_path,
        analysis_type='classification'
    )
    
    # Verify results
    assert result['analysis_type'] == 'classification'
    assert len(result['predictions']) == 2
    assert result['predictions'][0]['label'] == 'dog'
    
    # Verify status updates
    assert mock_update_status.call_count == 2
    # First call should be PROCESSING
    call_args = mock_update_status.call_args_list[0]
    assert call_args[0][1] == 'test-job-123'
    assert call_args[0][2] == JobStatus.PROCESSING


@patch('src.tasks.Session')
@patch('src.tasks.perform_ai_analysis')
@patch('src.tasks.update_job_status')
def test_process_image_task_object_detection_success(
    mock_update_status,
    mock_perform_analysis,
    mock_session,
    sample_image_path
):
    """Test successful object detection task."""
    # Mock analysis results
    mock_perform_analysis.return_value = {
        'analysis_type': 'object_detection',
        'detections': [
            {
                'label': 'person',
                'score': 0.95,
                'box': {'xmin': 10.0, 'ymin': 20.0, 'xmax': 100.0, 'ymax': 200.0}
            }
        ],
        'count': 1
    }
    
    # Mock session
    mock_session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_instance
    
    # Create mock self for bound task
    mock_self = MagicMock()
    mock_self.request.retries = 0
    mock_self.max_retries = 3
    
    # Execute task
    result = process_image_task(
        mock_self,
        job_id='test-job-456',
        image_path=sample_image_path,
        analysis_type='object_detection'
    )
    
    # Verify results
    assert result['analysis_type'] == 'object_detection'
    assert result['count'] == 1
    assert result['detections'][0]['label'] == 'person'


@patch('src.tasks.Session')
@patch('src.tasks.perform_ai_analysis')
@patch('src.tasks.update_job_status')
def test_process_image_task_permanent_failure(
    mock_update_status,
    mock_perform_analysis,
    mock_session,
    sample_image_path
):
    """Test handling of permanent failures (e.g., invalid image)."""
    # Mock permanent failure
    mock_perform_analysis.side_effect = ValueError("Invalid image format")
    
    # Mock session
    mock_session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_instance
    
    # Create mock self for bound task
    mock_self = MagicMock()
    mock_self.request.retries = 0
    mock_self.max_retries = 3
    
    # Execute task (should raise ValueError)
    with pytest.raises(ValueError):
        process_image_task(
            mock_self,
            job_id='test-job-789',
            image_path=sample_image_path,
            analysis_type='classification'
        )
    
    # Verify status was updated to FAILED
    call_args = mock_update_status.call_args_list[-1]
    assert call_args[0][2] == JobStatus.FAILED
    assert 'Permanent error' in call_args[1]['error_message']


@patch('src.tasks.Session')
@patch('src.tasks.perform_ai_analysis')
@patch('src.tasks.update_job_status')
def test_process_image_task_transient_failure_retry(
    mock_update_status,
    mock_perform_analysis,
    mock_session,
    sample_image_path
):
    """Test handling of transient failures with retry."""
    # Mock transient failure
    mock_perform_analysis.side_effect = ConnectionError("Network error")
    
    # Mock session
    mock_session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_instance
    
    # Create a mock self with retry capability
    mock_self = MagicMock()
    mock_self.request.retries = 0
    mock_self.max_retries = 3
    mock_self.retry = MagicMock(side_effect=Exception("Retry triggered"))
    
    # The task should attempt to retry
    with pytest.raises(Exception):
        process_image_task(
            mock_self,
            job_id='test-job-retry',
            image_path=sample_image_path,
            analysis_type='classification'
        )


@patch('src.utils.get_classification_pipeline')
def test_perform_classification(mock_get_pipeline):
    """Test the perform_classification function."""
    from src.utils import perform_classification
    from PIL import Image
    
    # Mock image
    mock_image = Image.new('RGB', (224, 224), color='blue')
    
    # Mock pipeline
    mock_classifier = MagicMock()
    mock_classifier.return_value = [
        {'label': 'dog', 'score': 0.95},
        {'label': 'cat', 'score': 0.03},
        {'label': 'bird', 'score': 0.01},
        {'label': 'fish', 'score': 0.005},
        {'label': 'horse', 'score': 0.005}
    ]
    mock_get_pipeline.return_value = mock_classifier
    
    # Execute
    result = perform_classification(mock_image)
    
    # Verify
    assert result['analysis_type'] == 'classification'
    assert 'predictions' in result
    assert len(result['predictions']) == 5
    assert result['predictions'][0]['label'] == 'dog'
    assert result['predictions'][0]['score'] == 0.95


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
