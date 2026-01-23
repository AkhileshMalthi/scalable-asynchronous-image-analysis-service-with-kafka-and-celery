#!/usr/bin/env python
"""
Download sample images for testing the Image Analysis API.
"""

import os
import urllib.request
from pathlib import Path

# Sample images from public sources
SAMPLE_IMAGES = {
    "dog.jpg": "https://images.unsplash.com/photo-1543466835-00a7907e9de1?w=500&q=80",
    "cat.jpg": "https://images.unsplash.com/photo-1574158622682-e40e69881006?w=500&q=80",
    "person.jpg": "https://images.unsplash.com/photo-1506794778202-cad84cf45f1d?w=500&q=80",
    "car.jpg": "https://images.unsplash.com/photo-1494976388531-d1058494cdd8?w=500&q=80",
}


def download_sample_image(filename: str, url: str, output_dir: str = "sample_images"):
    """Download a sample image."""
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, filename)
    
    if os.path.exists(output_path):
        print(f"✓ {filename} already exists")
        return output_path
    
    try:
        print(f"Downloading {filename}...")
        urllib.request.urlretrieve(url, output_path)
        print(f"✓ Downloaded {filename}")
        return output_path
    except Exception as e:
        print(f"✗ Failed to download {filename}: {str(e)}")
        return None


def main():
    """Main function."""
    print("📥 Downloading sample images for testing...\n")
    
    downloaded = []
    for filename, url in SAMPLE_IMAGES.items():
        path = download_sample_image(filename, url)
        if path:
            downloaded.append(path)
    
    print(f"\n✅ Downloaded {len(downloaded)}/{len(SAMPLE_IMAGES)} images")
    
    if downloaded:
        print("\n📝 Usage examples:")
        print(f"  python examples/example_client.py {downloaded[0]} classification")
        print(f"  python examples/example_client.py {downloaded[0]} object_detection")
        print(f"\nOr with curl:")
        print(f"  curl -X POST 'http://localhost:8000/upload-image' \\")
        print(f"    -F 'file=@{downloaded[0]}' \\")
        print(f"    -F 'analysis_type=classification'")


if __name__ == "__main__":
    main()
