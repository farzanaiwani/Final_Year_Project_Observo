"""
S3 Client utility for creating AWS S3 client with credentials from environment variables.
"""
import os
import boto3
from botocore.config import Config
from dotenv import load_dotenv


def get_s3_client():
    """
    Create and return an S3 client using credentials from environment variables.
    
    Required environment variables:
    - AWS_ACCESS_KEY_ID
    - AWS_SECRET_ACCESS_KEY
    - AWS_REGION
    - AWS_BUCKET (optional, but usually needed)
    
    Returns:
        boto3.client: Configured S3 client
    
    Raises:
        ValueError: If required environment variables are missing
    """
    # Load environment variables from .env file
    load_dotenv()
    
    # Get AWS credentials from environment
    access_key = os.getenv("AWS_ACCESS_KEY_ID")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
    region = os.getenv("AWS_REGION")
    bucket = os.getenv("AWS_BUCKET")
    
    if not access_key or not secret_key:
        raise ValueError("AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set in environment variables")
    
    if not region:
        raise ValueError("AWS_REGION must be set in environment variables")
    
    # Create S3 client with credentials
    s3_client = boto3.client(
        's3',
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
        config=Config(signature_version='s3v4')
    )
    
    return s3_client


