def destroy_vm(slug: str):
    emp_dir = REPO_ROOT / "iac" / "employees" / slug
    if not emp_dir.exists():
        print(f"No Terraform folder found at {emp_dir}, skipping VM destroy.")
        return

    if (emp_dir / ".terraform").exists():
        subprocess.run(["terraform", "destroy", "-auto-approve"], cwd=emp_dir, check=True)
    shutil.rmtree(emp_dir)