
import os
from pathlib import Path
from urllib.parse import quote

import boto3
from dotenv import load_dotenv
from botocore.config import Config

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET")
ENDPOINT_URL = os.getenv("AWS_ENDPOINT_URL_S3")

if not BUCKET_NAME or not ENDPOINT_URL:
    raise RuntimeError("Neon Storage configuration is missing")

storage_client = boto3.client(
    "s3",
    endpoint_url=ENDPOINT_URL,
    region_name=os.getenv("AWS_REGION"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    config=Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"}
    )
)


def check_storage_connection():
    return storage_client.head_bucket(Bucket=BUCKET_NAME)


def upload_file(file_object, storage_key, content_type):
    return storage_client.put_object(
        Bucket=BUCKET_NAME,
        Key=storage_key,
        Body=file_object,
        ContentType=content_type
    )


def delete_file(storage_key):
    return storage_client.delete_object(
        Bucket=BUCKET_NAME,
        Key=storage_key
    )


def generate_download_url(storage_key, filename=None):
    params = {
        "Bucket": BUCKET_NAME,
        "Key": storage_key
    }

    if filename:
        params["ResponseContentDisposition"] = (
            f"attachment; filename*=UTF-8''{quote(filename)}"
        )

    return storage_client.generate_presigned_url(
        "get_object",
        Params=params,
        ExpiresIn=3600
    )
