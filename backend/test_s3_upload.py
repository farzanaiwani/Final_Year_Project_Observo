from backend.utils.s3_client import get_s3_client
from dotenv import load_dotenv
import uuid
import os

# Load environment variables
load_dotenv()

bucket = os.getenv("AWS_BUCKET")
if not bucket:
    print("ERROR: AWS_BUCKET not set in environment variables")
    exit(1)

s3 = get_s3_client()

key = f"test_upload/{uuid.uuid4()}.txt"

try:
    s3.put_object(Bucket=bucket, Key=key, Body=b"hello world")
    print("SUCCESS: Uploaded to S3 ->", key)
except Exception as e:
    print("ERROR uploading:", e)
