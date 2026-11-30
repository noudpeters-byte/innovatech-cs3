# Read outputs from Layer 1 (network-and-data)
data "terraform_remote_state" "network" {
  backend = "local"

  config = {
    path = "../network-and-data/terraform.tfstate"
  }
}

# Automatically find the latest Ubuntu 24.04 LTS AMI in eu-central-1
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical (official Ubuntu publisher)

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}