resource "aws_db_subnet_group" "rds" {
  name       = "${var.project_name}-rds-subnet-group"
  subnet_ids = [aws_subnet.private_1.id, aws_subnet.private_2.id]

  tags = {
    Name = "${var.project_name}-rds-subnet-group"
  }
}

# Automatically pick the default Aurora PostgreSQL version in eu-central-1
data "aws_rds_engine_version" "aurora_pg" {
  engine = "aurora-postgresql"
}

# 1. Aurora Cluster (Storage & Security)
resource "aws_rds_cluster" "aurora" {
  cluster_identifier = "${var.project_name}-aurora-pg"
  engine             = "aurora-postgresql"
  engine_mode        = "provisioned" # Serverless v2 uses "provisioned" engine_mode
  engine_version     = data.aws_rds_engine_version.aurora_pg.version

  database_name               = "innovatech_hr"
  master_username             = "hr_admin"
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.rds.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  storage_encrypted      = true

  # Auto-pause after 5 minutes idle -> $0 compute cost when not testing!
  serverlessv2_scaling_configuration {
    min_capacity             = 0
    max_capacity             = 1.0
    seconds_until_auto_pause = 300
  }

  deletion_protection = false
  skip_final_snapshot = true

  tags = {
    Name = "${var.project_name}-aurora-pg"
  }
}

# 2. Serverless v2 Compute Instance inside the Cluster
resource "aws_rds_cluster_instance" "writer" {
  identifier          = "${var.project_name}-aurora-writer"
  cluster_identifier  = aws_rds_cluster.aurora.id
  instance_class      = "db.serverless"
  engine              = aws_rds_cluster.aurora.engine
  engine_version      = aws_rds_cluster.aurora.engine_version
  publicly_accessible = false
}