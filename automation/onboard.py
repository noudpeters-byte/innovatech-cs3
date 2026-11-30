import argparse
import re
import subprocess
from pathlib import Path
import boto3

from config import (
    AWS_REGION,
    COGNITO_USER_POOL_ID,
    INSTANCE_PROFILE_NAME,
    SUBNET_ID,
    VPC_ID,
    get_db_connection,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def save_employee_db(name: str, email: str, department: str, role: str) -> int:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO employees (name, email, department, status, role)
                VALUES (%s, %s, %s, 'Onboarding', %s)
                RETURNING id;
                """,
                (name, email, department, role),
            )
            emp_id = cur.fetchone()[0]
            conn.commit()
            return emp_id


def update_status_db(emp_id: int, status: str):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE employees SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;",
                (status, emp_id),
            )
            conn.commit()


def create_cognito_user(email: str, role: str):
    cognito = boto3.client("cognito-idp", region_name=AWS_REGION)

    # Create user (MessageAction="SUPPRESS" prevents bounce errors on test .local emails)
    cognito.admin_create_user(
        UserPoolId=COGNITO_USER_POOL_ID,
        Username=email,
        UserAttributes=[
            {"Name": "email", "Value": email},
            {"Name": "email_verified", "Value": "true"},
        ],
        TemporaryPassword="TempPassword123!",
        MessageAction="SUPPRESS",
    )

    # Assign employee to their RBAC group (Role1 or Role2)
    cognito.admin_add_user_to_group(
        UserPoolId=COGNITO_USER_POOL_ID,
        Username=email,
        GroupName=role,
    )


def provision_vm(slug: str, role: str):
    emp_dir = REPO_ROOT / "iac" / "employees" / slug
    emp_dir.mkdir(parents=True, exist_ok=True)

    tf_content = f'''terraform {{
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
  role                  = "{role}"
  vpc_id                = "{VPC_ID}"
  subnet_id             = "{SUBNET_ID}"
  instance_profile_name = "{INSTANCE_PROFILE_NAME}"
}}

output "instance_id" {{
  value = module.workstation.instance_id
}}
'''
    (emp_dir / "main.tf").write_text(tf_content)

    subprocess.run(["terraform", "init"], cwd=emp_dir, check=True)
    subprocess.run(["terraform", "apply", "-auto-approve"], cwd=emp_dir, check=True)


def main():
    parser = argparse.ArgumentParser(description="Onboard a new Innovatech employee")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--department", required=True)
    parser.add_argument("--role", required=True, choices=["Role1", "Role2"])
    args = parser.parse_args()

    slug = make_slug(args.name)
    print(f"[1/4] Saving {args.name} to Aurora PostgreSQL (Status: Onboarding)...")
    emp_id = save_employee_db(args.name, args.email, args.department, args.role)

    print(f"[2/4] Creating Cognito account and assigning group '{args.role}'...")
    create_cognito_user(args.email, args.role)

    print(f"[3/4] Provisioning Ubuntu VM with security baseline & '{args.role}' apps...")
    provision_vm(slug, args.role)

    print("[4/4] Updating Aurora PostgreSQL status to 'Active'...")
    update_status_db(emp_id, "Active")

    print(f"DONE! {args.name} ({args.role}) is fully onboarded.")


if __name__ == "__main__":
    main()