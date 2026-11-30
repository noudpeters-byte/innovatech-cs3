terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "eu-central-1"
}

data "terraform_remote_state" "network" {
  backend = "local"
  config  = { path = "../../network-and-data/terraform.tfstate" }
}

data "terraform_remote_state" "platform" {
  backend = "local"
  config  = { path = "../../platform-and-iam/terraform.tfstate" }
}

module "workstation" {
  source                = "../../employee-vm"
  employee_id           = "jane-doe"
  role                  = "Role1"
  vpc_id                = data.terraform_remote_state.network.outputs.vpc_id
  subnet_id             = data.terraform_remote_state.network.outputs.public_subnet_id
  instance_profile_name = data.terraform_remote_state.platform.outputs.employee_vm_instance_profile_name
}

output "instance_id" {
  value = module.workstation.instance_id
}