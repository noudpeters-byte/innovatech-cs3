import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Literal

import boto3
import psycopg2
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from pydantic import BaseModel, EmailStr

from auth import require_hr_or_it, verify_cognito_token

app = FastAPI(
    title="Innovatech HR Self-Service API",
    description="Automates employee lifecycle across Aurora PostgreSQL, Cognito, and EC2 VMs",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

AWS_REGION = os.getenv("AWS_REGION", "eu-central-1")
VPC_ID = os.environ["VPC_ID"]
SUBNET_ID = os.environ["SUBNET_ID"]
INSTANCE_PROFILE_NAME = os.environ["INSTANCE_PROFILE_NAME"]
COGNITO_USER_POOL_ID = os.environ["COGNITO_USER_POOL_ID"]
RDS_ENDPOINT = os.environ["RDS_ENDPOINT"]
RDS_SECRET_ARN = os.environ["RDS_SECRET_ARN"]

IAC_BASE = Path(os.getenv("IAC_BASE_DIR", "/app/iac"))


class OnboardRequest(BaseModel):
    name: str
    email: EmailStr
    department: str
    role: Literal["Role1", "Role2"]


class OffboardRequest(BaseModel):
    email: EmailStr


def get_db_connection():
    secrets = boto3.client("secretsmanager", region_name=AWS_REGION)
    creds = json.loads(secrets.get_secret_value(SecretId=RDS_SECRET_ARN)["SecretString"])
    return psycopg2.connect(
        host=RDS_ENDPOINT,
        port=5432,
        dbname="innovatech_hr",
        user=creds["username"],
        password=creds["password"],
        sslmode="require",
    )


@app.on_event("startup")
def init_db():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    email VARCHAR(150) UNIQUE NOT NULL,
                    department VARCHAR(100) NOT NULL,
                    status VARCHAR(30) NOT NULL DEFAULT 'Onboarding',
                    role VARCHAR(50) NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            conn.commit()


def make_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def run_onboarding_task(emp_id: int, req: OnboardRequest):
    slug = make_slug(req.name)
    cognito = boto3.client("cognito-idp", region_name=AWS_REGION)

    try:
        cognito.admin_create_user(
            UserPoolId=COGNITO_USER_POOL_ID,
            Username=req.email,
            UserAttributes=[
                {"Name": "email", "Value": req.email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword="TempPassword123!",
            MessageAction="SUPPRESS",
        )
        cognito.admin_add_user_to_group(
            UserPoolId=COGNITO_USER_POOL_ID,
            Username=req.email,
            GroupName=req.role,
        )

        emp_dir = IAC_BASE / "employees" / slug
        emp_dir.mkdir(parents=True, exist_ok=True)
        (emp_dir / "main.tf").write_text(
            f'''terraform {{
  required_providers {{
    aws = {{
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }}
  }}
}}
provider "aws" {{
  region = "{AWS_REGION}"
}}
module "workstation" {{
  source                = "../../employee-vm"
  employee_id           = "{slug}"
  role                  = "{req.role}"
  vpc_id                = "{VPC_ID}"
  subnet_id             = "{SUBNET_ID}"
  instance_profile_name = "{INSTANCE_PROFILE_NAME}"
}}
'''
        )
        subprocess.run(["terraform", "init"], cwd=emp_dir, check=True)
        subprocess.run(["terraform", "apply", "-auto-approve"], cwd=emp_dir, check=True)
        final_status = "Active"
    except Exception as exc:
        print(f"Onboarding failed for employee {emp_id}: {exc}")
        final_status = "Failed"

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE employees SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;",
                (final_status, emp_id),
            )
            conn.commit()


def run_offboarding_task(emp_id: int, name: str, email: str):
    slug = make_slug(name)
    cognito = boto3.client("cognito-idp", region_name=AWS_REGION)

    try:
        groups = cognito.admin_list_groups_for_user(
            UserPoolId=COGNITO_USER_POOL_ID, Username=email
        ).get("Groups", [])
        for grp in groups:
            cognito.admin_remove_user_from_group(
                UserPoolId=COGNITO_USER_POOL_ID, Username=email, GroupName=grp["GroupName"]
            )
        cognito.admin_disable_user(UserPoolId=COGNITO_USER_POOL_ID, Username=email)

        emp_dir = IAC_BASE / "employees" / slug
        if emp_dir.exists():
            if (emp_dir / ".terraform").exists():
                subprocess.run(["terraform", "destroy", "-auto-approve"], cwd=emp_dir, check=True)
            shutil.rmtree(emp_dir)
        final_status = "Offboarded"
    except Exception as exc:
        print(f"Offboarding failed for employee {emp_id}: {exc}")
        final_status = "Failed"

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE employees SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;",
                (final_status, emp_id),
            )
            conn.commit()


@app.get("/api/my-workstation")
def get_my_workstation(user: dict = Depends(verify_cognito_token)):
    email = user.get("email") or user.get("username")
    groups = user.get("cognito:groups", [])

    # 1. Look up employee in Aurora DB
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, department, status, role FROM employees WHERE email = %s;",
                (email,),
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="No employee record found for your account.")

    emp_id, name, department, status, role = row
    slug = make_slug(name)

    # 2. Look up the EC2 Instance ID using AWS tags
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    instances = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Employee", "Values": [slug]},
            {"Name": "instance-state-name", "Values": ["running", "pending"]},
        ]
    ).get("Reservations", [])

    instance_id = None
    if instances and instances[0].get("Instances"):
        instance_id = instances[0]["Instances"][0]["InstanceId"]

    # 3. Determine Role-based Application Entitlements
    if role == "Role1":
        installed_apps = ["Docker Engine (Container Runtime)", "Git (Version Control)"]
        restricted_apps = ["SQLite Database Engine"]
        role_title = "Role 1 — Cloud & Software Developer"
    elif role == "Role2":
        installed_apps = ["SQLite3 Database Engine", "Financial Data Utilities"]
        restricted_apps = ["Docker Engine"]
        role_title = "Role 2 — Financial & Business Analyst"
    else:
        installed_apps = []
        restricted_apps = []
        role_title = role

    ssm_session_url = (
        f"https://{AWS_REGION}.console.aws.amazon.com/systems-manager/session-manager/{instance_id}?region={AWS_REGION}"
        if instance_id
        else None
    )

    return {
        "employee_id": emp_id,
        "name": name,
        "email": email,
        "department": department,
        "role": role,
        "role_title": role_title,
        "status": status,
        "instance_id": instance_id or "Provisioning...",
        "installed_apps": installed_apps,
        "restricted_apps": restricted_apps,
        "security_baseline": "CIS Benchmark: UFW Firewall Active, Inbound SSH Port 22 Closed",
        "ssm_session_url": ssm_session_url,
    }


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/employees")
def list_employees(_user: dict = Depends(require_hr_or_it)):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, email, department, status, role, updated_at FROM employees ORDER BY id DESC;"
            )
            rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "name": r[1],
            "email": r[2],
            "department": r[3],
            "status": r[4],
            "role": r[5],
            "updated_at": r[6].isoformat() if r[6] else None,
        }
        for r in rows
    ]


@app.post("/api/onboard", status_code=202)
def onboard_employee(
    req: OnboardRequest,
    background_tasks: BackgroundTasks,
    _user: dict = Depends(require_hr_or_it),
):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM employees WHERE email = %s;", (req.email,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="Employee email already exists")
            cur.execute(
                "INSERT INTO employees (name, email, department, status, role) VALUES (%s, %s, %s, 'Onboarding', %s) RETURNING id;",
                (req.name, req.email, req.department, req.role),
            )
            emp_id = cur.fetchone()[0]
            conn.commit()

    background_tasks.add_task(run_onboarding_task, emp_id, req)
    return {"message": "Onboarding started", "employee_id": emp_id, "status": "Onboarding"}


@app.post("/api/offboard", status_code=202)
def offboard_employee(
    req: OffboardRequest,
    background_tasks: BackgroundTasks,
    _user: dict = Depends(require_hr_or_it),
):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, status FROM employees WHERE email = %s;", (req.email,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Employee not found")
            emp_id, name, _ = row
            cur.execute("UPDATE employees SET status = 'Offboarding' WHERE id = %s;", (emp_id,))
            conn.commit()

    background_tasks.add_task(run_offboarding_task, emp_id, name, req.email)
    return {"message": "Offboarding started", "employee_id": emp_id, "status": "Offboarding"}