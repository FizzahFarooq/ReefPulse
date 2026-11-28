"""Create the MinIO bucket if it does not exist. Run once after `docker compose up -d`.

python scripts/init_storage.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from minio import Minio  # noqa: E402

from app.config import Config  # noqa: E402

client = Minio(
    Config.MINIO_ENDPOINT,
    access_key=Config.MINIO_ACCESS_KEY,
    secret_key=Config.MINIO_SECRET_KEY,
    secure=Config.MINIO_SECURE,
)
if client.bucket_exists(Config.MINIO_BUCKET):
    print(f"Bucket '{Config.MINIO_BUCKET}' already exists.")
else:
    client.make_bucket(Config.MINIO_BUCKET)
    print(f"Created bucket '{Config.MINIO_BUCKET}'.")
