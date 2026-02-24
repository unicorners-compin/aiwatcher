import os
import sys
from minio import Minio

# Add the project root to the Python path to import config
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

def push_config():
    print(">>> Preparing to push config.py to MinIO...")
    
    # 1. Initialize MinIO Client
    endpoint = config.MINIO_ENDPOINT.replace('http://', '').replace('https://', '').rstrip('/')
    client = Minio(
        endpoint,
        access_key=config.MINIO_ACCESS_KEY,
        secret_key=config.MINIO_SECRET_KEY,
        secure=config.MINIO_SECURE
    )
    
    bucket_name = 'config'
    config_file_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config.py')

    # 2. Ensure bucket exists
    if not client.bucket_exists(bucket_name):
        print(f"Bucket '{bucket_name}' not found. Creating it...")
        client.make_bucket(bucket_name)
    
    # 3. Upload file
    try:
        print(f"Uploading {config_file_path}...")
        client.fput_object(bucket_name, 'config.py', config_file_path)
        print(f">>> ✅ Success! config.py has been securely backed up to bucket '{bucket_name}'.")
    except Exception as e:
        print(f">>> ❌ Error uploading config: {e}")

if __name__ == "__main__":
    push_config()
