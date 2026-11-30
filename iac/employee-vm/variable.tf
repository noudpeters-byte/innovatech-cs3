variable "project_name" {
  type    = string
  default = "innovatech"
}

variable "employee_id" {
  description = "Short unique slug for the employee (e.g. jane-doe)"
  type        = string
}

variable "role" {
  description = "Employee role: Role1 or Role2"
  type        = string

  validation {
    condition     = contains(["Role1", "Role2"], var.role)
    error_message = "Role must be either 'Role1' or 'Role2'."
  }
}

variable "vpc_id" {
  type = string
}

variable "subnet_id" {
  type = string
}

variable "instance_profile_name" {
  type = string
}