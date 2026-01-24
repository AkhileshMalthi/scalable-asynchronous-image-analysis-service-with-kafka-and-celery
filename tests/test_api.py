"""Unit and integration tests for FastAPI endpoints."""

import io
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, SQLModel
from sqlmodel.pool import StaticPool
from PIL import Image
from src.main import app


# Test database setup
@pytest.fixture(name="session")
def session_fixture():
    """Create a test database session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def mock_kafka_producer():
    """Mock Kafka producer for tests."""
    mock_prod = MagicMock()
    mock_prod.send.return_value = MagicMock()  # Mock Future
    return mock_prod


@pytest.fixture
def client(mock_kafka_producer):
    """Create a test client with mocked Kafka producer."""
    # Override dependency to return mock
    def override_get_kafka_producer():
        return mock_kafka_producer
    
    from src.main import app
    app.dependency_overrides[get_kafka_producer] = override_get_kafka_producer
    
    yield TestClient(app)
    
    # Cleanup
    app.dependency_overrides.clear()


from src.kafka_producer import get_kafka_producer


@pytest.fixture
def sample_image():
    """Create a sample test image."""
    img = Image.new('RGB', (224, 224), color='red')
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    return img_bytes


def test_root_endpoint(client):
    """Test the root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "version" in data
    assert "endpoints" in data


def test_health_check(client):
    """Test the health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@patch('src.main.get_kafka_producer')
def test_upload_image_success(mock_kafka_producer, client, sample_image):
    """Test successful image upload."""
    # The client fixture already sets up a mock Kafka producer
    # We just need to access it via dependency override
    
    # Upload image
    files = {"file": ("test.jpg", sample_image, "image/jpeg")}
    data = {"analysis_type": "classification"}
    response = client.post("/upload-image", files=files, data=data)
    
    # Verify response
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert data["status"] == "PENDING"
    assert "message" in data


def test_upload_image_invalid_file_type(client):
    """Test upload with invalid file type."""
    # Create a text file
    text_file = io.BytesIO(b"This is a text file")
    
    files = {"file": ("test.txt", text_file, "text/plain")}
    data = {"analysis_type": "classification"}
    response = client.post("/upload-image", files=files, data=data)
    
    # Should return 400 error
    assert response.status_code == 400
    assert "Invalid file type" in response.json()["detail"]


def test_upload_image_too_large(client):
    """Test upload with file that's too large."""
    # Create a large fake image (mock the validation)
    with patch('src.main.validate_image_file') as mock_validate:
        mock_validate.return_value = (False, "File too large. Maximum size: 10.0MB")
        
        img = Image.new('RGB', (100, 100), color='blue')
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='JPEG')
        img_bytes.seek(0)
        
        files = {"file": ("test.jpg", img_bytes, "image/jpeg")}
        data = {"analysis_type": "classification"}
        response = client.post("/upload-image", files=files, data=data)
        
        assert response.status_code == 400
        assert "File too large" in response.json()["detail"]


def test_get_job_status_not_found(client):
    """Test getting status for non-existent job."""
    response = client.get("/job-status/non-existent-job-id")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"]


@patch('src.main.get_job')
def test_get_job_status_success(mock_get_job, client):
    """Test getting status for existing job."""
    # Mock job data
    from datetime import datetime
    mock_job = MagicMock()
    mock_job.job_id = "test-job-123"
    mock_job.status = "COMPLETED"  # Use uppercase to match JobStatus enum
    mock_job.results = '{"analysis_type": "classification", "predictions": [{"label": "cat", "score": 0.95}]}'
    mock_job.error_message = None
    mock_job.created_at = datetime.utcnow()
    mock_job.updated_at = datetime.utcnow()
    
    mock_get_job.return_value = mock_job
    
    response = client.get("/job-status/test-job-123")
    assert response.status_code == 200
    data = response.json()
    assert data["job_id"] == "test-job-123"
    assert data["status"] == "COMPLETED"
    assert "results" in data
    assert data["results"]["analysis_type"] == "classification"


def test_upload_image_object_detection(client, sample_image):
    """Test upload with object detection analysis type."""
    with patch('src.main.get_kafka_producer') as mock_kafka_producer:
        mock_producer = MagicMock()
        mock_kafka_producer.return_value = mock_producer
        
        files = {"file": ("test.jpg", sample_image, "image/jpeg")}
        data = {"analysis_type": "object_detection"}
        response = client.post("/upload-image", files=files, data=data)
        
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "PENDING"


@patch('src.main.get_kafka_producer')
def test_upload_image_kafka_failure(mock_kafka_producer, client, sample_image):
    """Test handling of Kafka producer failure."""
    # Set up a failing mock producer
    mock_producer = MagicMock()
    mock_producer.send_job_message.side_effect = Exception("Kafka connection failed")
    
    def override_get_kafka_producer():
        return mock_producer
    
    from src.main import app
    app.dependency_overrides[get_kafka_producer] = override_get_kafka_producer
    test_client = TestClient(app)
    
    try:
        files = {"file": ("test.jpg", sample_image, "image/jpeg")}
        data = {"analysis_type": "classification"}
        response = test_client.post("/upload-image", files=files, data=data)
        
        # Should return 500 error
        assert response.status_code == 500
        assert "Failed to queue job" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
