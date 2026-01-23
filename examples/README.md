# Examples and Demo Scripts

This directory contains example scripts and utilities for testing the Image Analysis API.

## Scripts

### `example_client.py`
Demo client script that shows how to:
- Test API health endpoint
- Upload images for analysis
- Check job status and wait for completion
- Parse and display results

**Usage:**
```bash
python examples/example_client.py <image_path> [classification|object_detection]
```

**Examples:**
```bash
# Classification
python examples/example_client.py sample_images/dog.jpg classification

# Object detection
python examples/example_client.py sample_images/person.jpg object_detection
```

### `download_samples.py`
Utility script to download sample test images from Unsplash.

**Usage:**
```bash
python examples/download_samples.py
```

This downloads images to `sample_images/` directory:
- `dog.jpg` - Good for classification testing
- `cat.jpg` - Good for classification testing  
- `person.jpg` - Good for object detection testing
- `car.jpg` - Good for object detection testing

## Quick Start

1. Download sample images:
   ```bash
   python examples/download_samples.py
   ```

2. Start the API (see main README)

3. Test with sample images:
   ```bash
   python examples/example_client.py sample_images/dog.jpg classification
   ```

## Alternative Testing

You can also test with curl:
```bash
# Upload image
curl -X POST 'http://localhost:8000/upload-image' \
  -F 'file=@sample_images/dog.jpg' \
  -F 'analysis_type=classification'

# Check status (replace JOB_ID)
curl http://localhost:8000/job-status/JOB_ID
```