# 1. Allow EC2 instances to assume this IAM Role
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

resource "aws_iam_role_policy_attachment" "app_policy" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = aws_iam_policy.app_least_privilege.arn
}

# 3. Allow secure AWS Systems Manager (Session Manager) access instead of SSH keys
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.k3s_node.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# 4. Wrapper so EC2 can attach the IAM Role
resource "aws_iam_instance_profile" "k3s_node" {
  name = "${var.project_name}-k3s-instance-profile"
  role = aws_iam_role.k3s_node.name
}