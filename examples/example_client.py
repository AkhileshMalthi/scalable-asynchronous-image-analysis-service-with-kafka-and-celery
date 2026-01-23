#!/usr/bin/env python
"""
Sample client script to test the Image Analysis API.
"""

import requests
import time
import sys
from pathlib import Path


API_BASE_URL = "http://localhost:8000"


def test_health():
    """Test the health endpoint."""
    print("🔍 Testing health endpoint...")
    response = requests.get(f"{API_BASE_URL}/health")
    if response.status_code == 200:
        print("✅ API is healthy")
        return True
    else:
        print("❌ API health check failed")
        return False


def upload_image(image_path: str, analysis_type: str = "classification"):
    """Upload an image for analysis."""
    print(f"\n📤 Uploading image: {image_path}")
    print(f"   Analysis type: {analysis_type}")
    
    if not Path(image_path).exists():
        print(f"❌ Image file not found: {image_path}")
        return None
    
    with open(image_path, 'rb') as f:
        files = {'file': f}
        data = {'analysis_type': analysis_type}
        response = requests.post(f"{API_BASE_URL}/upload-image", files=files, data=data)
    
    if response.status_code == 202:
        job_data = response.json()
        print(f"✅ Upload successful!")
        print(f"   Job ID: {job_data['job_id']}")
        print(f"   Status: {job_data['status']}")
        return job_data['job_id']
    else:
        print(f"❌ Upload failed: {response.status_code}")
        print(f"   Error: {response.json().get('detail', 'Unknown error')}")
        return None


def check_job_status(job_id: str, wait: bool = True):
    """Check the status of a job."""
    print(f"\n🔍 Checking job status: {job_id}")
    
    if wait:
        print("   Waiting for job to complete...")
        max_attempts = 60
        attempt = 0
        
        while attempt < max_attempts:
            response = requests.get(f"{API_BASE_URL}/job-status/{job_id}")
            
            if response.status_code == 200:
                job_data = response.json()
                status = job_data['status']
                
                if status in ['COMPLETED', 'FAILED']:
                    print(f"\n{'✅' if status == 'COMPLETED' else '❌'} Job {status.lower()}")
                    print(f"   Status: {status}")
                    
                    if status == 'COMPLETED' and job_data.get('results'):
                        print("\n📊 Results:")
                        results = job_data['results']
                        
                        if results.get('analysis_type') == 'classification':
                            print("   Top predictions:")
                            for pred in results.get('predictions', [])[:5]:
                                print(f"      - {pred['label']}: {pred['score']:.4f}")
                        
                        elif results.get('analysis_type') == 'object_detection':
                            detections = results.get('detections', [])
                            print(f"   Found {len(detections)} objects:")
                            for det in detections[:10]:
                                box = det['box']
                                print(f"      - {det['label']} ({det['score']:.4f})")
                                print(f"        Box: [{box['xmin']:.1f}, {box['ymin']:.1f}, {box['xmax']:.1f}, {box['ymax']:.1f}]")
                    
                    elif status == 'FAILED':
                        print(f"   Error: {job_data.get('error_message', 'Unknown error')}")
                    
                    return job_data
                
                else:
                    print(f"   Status: {status} (attempt {attempt + 1}/{max_attempts})")
                    time.sleep(2)
                    attempt += 1
            else:
                print(f"❌ Failed to check status: {response.status_code}")
                return None
        
        print("⏰ Timeout waiting for job completion")
        return None
    
    else:
        response = requests.get(f"{API_BASE_URL}/job-status/{job_id}")
        if response.status_code == 200:
            job_data = response.json()
            print(f"   Status: {job_data['status']}")
            return job_data
        else:
            print(f"❌ Failed to check status: {response.status_code}")
            return None


def main():
    """Main function."""
    print("🚀 Image Analysis API Test Client\n")
    print("=" * 60)
    
    # Check if API is running
    if not test_health():
        print("\n⚠️  Please ensure the API is running at", API_BASE_URL)
        sys.exit(1)
    
    # Get image path from command line or use default
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        analysis_type = sys.argv[2] if len(sys.argv) > 2 else "classification"
    else:
        print("\n⚠️  No image provided. Usage:")
        print("   python examples/example_client.py <image_path> [classification|object_detection]")
        print("\n   Example:")
        print("   python examples/example_client.py sample_images/dog.jpg classification")
        sys.exit(1)
    
    # Upload image
    job_id = upload_image(image_path, analysis_type)
    if not job_id:
        sys.exit(1)
    
    # Check status
    result = check_job_status(job_id, wait=True)
    
    print("\n" + "=" * 60)
    if result and result['status'] == 'COMPLETED':
        print("✅ Test completed successfully!")
    else:
        print("❌ Test failed or job did not complete")
        sys.exit(1)


if __name__ == "__main__":
    main()
