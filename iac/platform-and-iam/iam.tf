# 1. Allow EC2 instances to assume the k3s IAM Role
resource "aws_iam_role" "k3s_node" {
  name = "${var.project_name}-k3s-node-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
      }
    ]
  })
}

# 2. Least-Privilege Policy: ONLY read our RDS secret + manage our Cognito pool
resource "aws_iam_policy" "app_least_privilege" {
  name        = "${var.project_name}-app-least-privilege"
  description = "Allows reading RDS secret and managing Cognito users for Innovatech"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ReadRDSSecretOnly"
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = data.terraform_remote_state.network.outputs.rds_secret_arn
      },
      {
        Sid    = "ManageCognitoPoolOnly"
        Effect = "Allow"
        Action = [
          "cognito-idp:AdminCreateUser",
          "cognito-idp:AdminDisableUser",
          "cognito-idp:AdminEnableUser",
          "cognito-idp:AdminAddUserToGroup",
          "cognito-idp:AdminRemoveUserFromGroup",
          "cognito-idp:AdminListGroupsForUser",
          "cognito-idp:AdminGetUser",
          "cognito-idp:ListUsers"
        ]
        Resource = aws_cognito_user_pool.main.arn
      }
    ]
  })
}

# Allow k3s node to push logs and metrics to AWS CloudWatch
resource "aws_iam_role_policy_attachment" "k3s_cloudwatch" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy"
}

resource "aws_iam_role_policy_attachment" "app_policy" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = aws_iam_policy.app_least_privilege.arn
}

# 3. Allow secure AWS Systems Manager (Session Manager) access to k3s node
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# 4. Wrapper so k3s EC2 can attach the IAM Role
resource "aws_iam_instance_profile" "k3s_node" {
  name = "${var.project_name}-k3s-instance-profile"
  role = aws_iam_role.k3s_node.name
}

# 5. Shared IAM Role & Profile for Employee VMs (enrolls devices into AWS Systems Manager)
resource "aws_iam_role" "employee_vm" {
  name = "${var.project_name}-employee-vm-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "employee_vm_ssm" {
  role       = aws_iam_role.employee_vm.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "employee_vm" {
  name = "${var.project_name}-employee-vm-profile"
  role = aws_iam_role.employee_vm.name
}

# 6. Least-Privilege Policy for managing Employee VMs from k3s
resource "aws_iam_policy" "employee_vm_management" {
  name        = "${var.project_name}-employee-vm-management"
  description = "Allows the application to manage employee EC2 instances"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ReadEC2Metadata"
        Effect = "Allow"
        Action = [
          "ec2:Describe*"
        ]
        Resource = "*"
      },
      {
        Sid    = "ManageEmployeeVMs"
        Effect = "Allow"
        Action = [
          "ec2:RunInstances",
          "ec2:TerminateInstances",
          "ec2:ModifyInstanceMetadataOptions",
          "ec2:CreateSecurityGroup",
          "ec2:DeleteSecurityGroup",
          "ec2:AuthorizeSecurityGroupEgress",
          "ec2:RevokeSecurityGroupEgress",
          "ec2:CreateTags",
          "ec2:DeleteTags"
        ]
        Resource = "*"
      },
      {
        Sid    = "PassEmployeeVMRoleOnly"
        Effect = "Allow"
        Action = [
          "iam:PassRole"
        ]
        Resource = aws_iam_role.employee_vm.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "k3s_vm_management" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = aws_iam_policy.employee_vm_management.arn
}