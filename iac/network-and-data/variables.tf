variable "aws_region" {
  description = "AWS region to deploy Innovatech infrastructure"
  type        = string
  default     = "eu-central-1" 
}

variable "project_name" {
  type    = string
  default = "innovatech"
}

variable "my_ip_cidr" {
  description = "84.86.100.221/32"
  type        = string
}
