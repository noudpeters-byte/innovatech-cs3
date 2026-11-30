import json
import os
import boto3
import psycopg2
from dotenv import load_dotenv

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "eu-central-1")
VPC_ID = os.environ["VPC_ID"]
SUBNET_ID = os.environ["SUBNET_ID"]
INSTANCE_PROFILE_NAME = os.environ["INSTANCE_PROFILE_NAME"]
COGNITO_USER_POOL_ID = os.environ["COGNITO_USER_POOL_ID"]
RDS_ENDPOINT = os.environ["RDS_ENDPOINT"]
RDS_SECRET_ARN = os.environ["RDS_SECRET_ARN"]


def get_db_connection():
    """Fetch DB credentials securely from AWS Secrets Manager and connect to Aurora."""
    secrets = boto3.client("secretsmanager", region_name=AWS_REGION)
    secret_val = secrets.get_secret_value(SecretId=RDS_SECRET_ARN)
    creds = json.loads(secret_val["SecretString"])

    return psycopg2.connect(
        host=RDS_ENDPOINT,
        port=5432,
        dbname="innovatech_hr",
        user=creds["username"],
        password=creds["password"],
        sslmode="require",  # Enforce TLS in transit (NFR-01)
    )