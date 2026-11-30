import argparse
import re
import shutil
import subprocess
from pathlib import Path
import boto3

from config import AWS_REGION, COGNITO_USER_POOL_ID, get_db_connection

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def get_employee_db(email: str):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, role, status FROM employees WHERE email = %s;",
                (email,),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError(f"No employee found with email: {email}")
            return {"id": row[0], "name": row[1], "role": row[2], "status": row[3]}


def update_status_db(emp_id: int, status: str):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE employees SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s;",
                (status, emp_id),
            )
            conn.commit()


def disable_cognito_user(email: str):
    cognito = boto3.client("cognito-idp", region_name=AWS_REGION)

    # 1. List and remove all group memberships (FR-13)
    groups = cognito.admin_list_groups_for_user(
        UserPoolId=COGNITO_USER_POOL_ID,
        Username=email,
    ).get("Groups", [])

    for grp in groups:
        cognito.admin_remove_user_from_group(
            UserPoolId=COGNITO_USER_POOL_ID,
            Username=email,
            GroupName=grp["GroupName"],
        )

    # 2. Disable the user account in Cognito (FR-12)
    cognito.admin_disable_user(
        UserPoolId=COGNITO_USER_POOL_ID,
        Username=email,
    )


def destroy_vm(slug: str):
    emp_dir = REPO_ROOT / "iac" / "employees" / slug
    if not emp_dir.exists():
        print(f"No Terraform folder found at {emp_dir}, skipping VM destroy.")
        return

    if (emp_dir / ".terraform").exists():
        subprocess.run(["terraform", "destroy", "-auto-approve"], cwd=emp_dir, check=True)
    shutil.rmtree(emp_dir)


def main():
    parser = argparse.ArgumentParser(description="Offboard an Innovatech employee")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    emp = get_employee_db(args.email)
    slug = make_slug(emp["name"])

    print(f"[1/4] Starting offboarding for {emp['name']} ({args.email})...")
    update_status_db(emp["id"], "Offboarding")

    print("[2/4] Removing Cognito groups and disabling account...")
    disable_cognito_user(args.email)

    print(f"[3/4] Destroying employee VM folder iac/employees/{slug}...")
    destroy_vm(slug)

    print("[4/4] Updating Aurora PostgreSQL status to 'Offboarded'...")
    update_status_db(emp["id"], "Offboarded")

    print(f"DONE! {emp['name']} has been completely offboarded.")


if __name__ == "__main__":
    main()