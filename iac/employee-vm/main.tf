data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

# Zero Trust Security Group: ZERO inbound ports allowed from anywhere!
resource "aws_security_group" "vm" {
  name        = "${var.project_name}-vm-${var.employee_id}-sg"
  description = "Zero inbound access; managed solely via AWS SSM"
  vpc_id      = var.vpc_id

  # No ingress blocks = 100% of inbound traffic is denied!

  egress {
    description = "Allow outbound for apt packages, security updates, and AWS SSM"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name     = "${var.project_name}-vm-${var.employee_id}-sg"
    Employee = var.employee_id
  }
}

resource "aws_instance" "workstation" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.micro"
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [aws_security_group.vm.id]
  iam_instance_profile        = var.instance_profile_name
  associate_public_ip_address = true

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required" # Enforce IMDSv2
  }

  root_block_device {
    volume_size = 12
    volume_type = "gp3"
    encrypted   = true
  }

  user_data = <<-EOF
              #!/bin/bash
              set -e
              export DEBIAN_FRONTEND=noninteractive

              # 1. Baseline Security Configuration (CIS-aligned)
              apt-get update -y
              apt-get install -y ufw unattended-upgrades
              ufw default deny incoming
              ufw default allow outgoing
              ufw --force enable

              # Harden SSH (no root login, no password auth)
              mkdir -p /etc/ssh/sshd_config.d
              cat <<SSHEOF > /etc/ssh/sshd_config.d/99-hardening.conf
              PermitRootLogin no
              PasswordAuthentication no
              SSHEOF
              systemctl reload ssh || true

              # Create dedicated non-root employee account
              useradd -m -s /bin/bash "${var.employee_id}" || true

              # 2. Role-Based Application Delivery
              ROLE="${var.role}"
              if [ "$ROLE" = "Role1" ]; then
                apt-get install -y docker.io
                usermod -aG docker "${var.employee_id}" || true
              elif [ "$ROLE" = "Role2" ]; then
                apt-get install -y sqlite3
              fi

              # 3. Ensure AWS SSM Agent is active for Device Management
              systemctl enable snap.amazon-ssm-agent.amazon-ssm-agent.service || true
              systemctl start snap.amazon-ssm-agent.amazon-ssm-agent.service || true
              EOF

  tags = {
    Name     = "${var.project_name}-vm-${var.employee_id}"
    Employee = var.employee_id
    Role     = var.role
    Managed  = "Innovatech-Lifecycle"
  }
}