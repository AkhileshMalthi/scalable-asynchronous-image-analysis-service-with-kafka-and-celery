"""Integration tests for the Image Analysis Service.

These tests run against real services (Kafka, Redis, API) using Docker Compose.
They are designed to be run in CI with docker compose already started.
"""

import os
import time
import pytest
import httpx
from PIL import Image
import io


# Check if we're in integration test mode (services are running)
INTEGRATION_TEST = os.environ.get("INTEGRATION_TEST", "false").lower() == "true"
API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")


def skip_if_no_integration():
    """Skip test if integration services aren't available."""
    if not INTEGRATION_TEST:
        try:
            response = httpx.get(f"{API_BASE_URL}/health", timeout=5)
            if response.status_code != 200:
                pytest.skip("API not available for integration tests")
        except httpx.RequestError:
            pytest.skip("API not available for integration tests")


@pytest.fixture
def api_client():
    """HTTP client for API requests."""
    return httpx.Client(base_url=API_BASE_URL, timeout=30.0)


@pytest.fixture
def sample_image_bytes():
    """Generate a sample test image in memory."""
    img = Image.new('RGB', (224, 224), color='blue')
    buffer = io.BytesIO()
    img.save(buffer, format='JPEG')
    buffer.seek(0)
    return buffer.getvalue()


class TestAPIIntegration:
    """Integration tests for API endpoints."""

    def test_health_endpoint(self, api_client):
        """Test health endpoint is responsive."""
        skip_if_no_integration()
        
        response = api_client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    def test_root_endpoint(self, api_client):
        """Test root endpoint returns service info."""
        skip_if_no_integration()
        
        response = api_client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data
        assert "endpoints" in data


class TestImageUploadIntegration:
    """Integration tests for image upload and processing flow."""

    def test_upload_image_returns_job_id(self, api_client, sample_image_bytes):
        """Test that uploading an image returns a job ID."""
        skip_if_no_integration()
        
        files = {"file": ("test.jpg", sample_image_bytes, "image/jpeg")}
        data = {"analysis_type": "classification"}
        
        response = api_client.post("/upload-image", files=files, data=data)
        
        assert response.status_code == 202
        result = response.json()
        assert "job_id" in result
        assert result["status"] == "PENDING"
        assert "message" in result

    def test_upload_invalid_file_type(self, api_client):
        """Test that invalid file types are rejected."""
        skip_if_no_integration()
        
        files = {"file": ("test.txt", b"not an image", "text/plain")}
        data = {"analysis_type": "classification"}
        
        response = api_client.post("/upload-image", files=files, data=data)
        
        assert response.status_code == 400
        assert "Invalid file type" in response.json()["detail"]

    def test_get_job_status_not_found(self, api_client):
        """Test 404 for non-existent job."""
        skip_if_no_integration()
        
        response = api_client.get("/job-status/non-existent-job-id")
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"]


class TestEndToEndFlow:
    """End-to-end integration tests for complete job processing."""

    def test_classification_job_completes(self, api_client, sample_image_bytes):
        """Test that a classification job eventually completes."""
        skip_if_no_integration()
        
        # Upload image
        files = {"file": ("test.jpg", sample_image_bytes, "image/jpeg")}
        data = {"analysis_type": "classification"}
        
        response = api_client.post("/upload-image", files=files, data=data)
        assert response.status_code == 202
        job_id = response.json()["job_id"]
        
        # Poll for completion (with timeout)
        max_wait = 180  # 3 minutes max for model loading + inference
        start_time = time.time()
        final_status = None
        
        while time.time() - start_time < max_wait:
            response = api_client.get(f"/job-status/{job_id}")
            assert response.status_code == 200
            
            result = response.json()
            final_status = result["status"]
            
            if final_status in ["COMPLETED", "FAILED"]:
                break
            
            time.sleep(5)
        
        # Verify completion
        assert final_status == "COMPLETED", f"Job did not complete in time. Final status: {final_status}"
        assert result["results"] is not None
        assert result["results"]["analysis_type"] == "classification"
        assert "predictions" in result["results"]
        assert len(result["results"]["predictions"]) > 0

    def test_object_detection_job_completes(self, api_client, sample_image_bytes):
        """Test that an object detection job eventually completes."""
        skip_if_no_integration()
        
        # Upload image
        files = {"file": ("test.jpg", sample_image_bytes, "image/jpeg")}
        data = {"analysis_type": "object_detection"}
        
        response = api_client.post("/upload-image", files=files, data=data)
        assert response.status_code == 202
        job_id = response.json()["job_id"]
        
        # Poll for completion (with timeout)
        max_wait = 180  # 3 minutes max
        start_time = time.time()
        final_status = None
        
        while time.time() - start_time < max_wait:
            response = api_client.get(f"/job-status/{job_id}")
            assert response.status_code == 200
            
            result = response.json()
            final_status = result["status"]
            
            if final_status in ["COMPLETED", "FAILED"]:
                break
            
            time.sleep(5)
        
        # Verify completion
        assert final_status == "COMPLETED", f"Job did not complete in time. Final status: {final_status}"
        assert result["results"] is not None
        assert result["results"]["analysis_type"] == "object_detection"

    def test_job_status_transitions(self, api_client, sample_image_bytes):
        """Test that job status transitions correctly: PENDING -> PROCESSING -> COMPLETED."""
        skip_if_no_integration()
        
        # Upload image
        files = {"file": ("test.jpg", sample_image_bytes, "image/jpeg")}
        data = {"analysis_type": "classification"}
        
        response = api_client.post("/upload-image", files=files, data=data)
        assert response.status_code == 202
        job_id = response.json()["job_id"]
        
        # Track status transitions
        observed_statuses = set()
        max_wait = 180
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            response = api_client.get(f"/job-status/{job_id}")
            result = response.json()
            observed_statuses.add(result["status"])
            
            if result["status"] == "COMPLETED":
                break
            
            time.sleep(2)
        
        # Verify we saw the expected status transitions
        assert "PENDING" in observed_statuses or "PROCESSING" in observed_statuses
        assert "COMPLETED" in observed_statuses


class TestKafkaConsumerIntegration:
    """Integration tests for Kafka consumer functionality."""

    def test_multiple_concurrent_jobs(self, api_client, sample_image_bytes):
        """Test that multiple jobs can be processed concurrently."""
        skip_if_no_integration()
        
        job_ids = []
        
        # Submit multiple jobs
        for i in range(3):
            files = {"file": (f"test_{i}.jpg", sample_image_bytes, "image/jpeg")}
            data = {"analysis_type": "classification"}
            
            response = api_client.post("/upload-image", files=files, data=data)
            assert response.status_code == 202
            job_ids.append(response.json()["job_id"])
        
        # Wait for all jobs to complete
        max_wait = 300  # 5 minutes for multiple jobs
        start_time = time.time()
        completed_jobs = set()
        
        while time.time() - start_time < max_wait:
            for job_id in job_ids:
                if job_id in completed_jobs:
                    continue
                    
                response = api_client.get(f"/job-status/{job_id}")
                if response.json()["status"] in ["COMPLETED", "FAILED"]:
                    completed_jobs.add(job_id)
            
            if len(completed_jobs) == len(job_ids):
                break
            
            time.sleep(5)
        
        # All jobs should complete
        assert len(completed_jobs) == len(job_ids), \
            f"Only {len(completed_jobs)}/{len(job_ids)} jobs completed"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
