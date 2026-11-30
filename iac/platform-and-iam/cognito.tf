resource "random_id" "cognito_suffix" {
  byte_length = 4
}

# 1. Cognito User Pool (the directory of Innovatech employees)
resource "aws_cognito_user_pool" "main" {
  name = "${var.project_name}-user-pool"

  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_numbers                  = true
    require_symbols                  = true
    require_uppercase                = true
    temporary_password_validity_days = 7
  }

  tags = {
    Name = "${var.project_name}-user-pool"
  }
}

# 2. Cognito Hosted Login Domain (must be globally unique)
resource "aws_cognito_user_pool_domain" "main" {
  domain       = "${var.project_name}-auth-${random_id.cognito_suffix.hex}"
  user_pool_id = aws_cognito_user_pool.main.id
}

# 3. App Client for the Nginx Frontend (OIDC Authorization Code + PKCE)
resource "aws_cognito_user_pool_client" "portal" {
  name         = "${var.project_name}-portal-client"
  user_pool_id = aws_cognito_user_pool.main.id

  # Public browser client: NO secret, uses PKCE instead
  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  supported_identity_providers         = ["COGNITO"]

  # Placeholder localhost URL for testing; we will add the k3s IP/domain once deployed
 callback_urls = ["https://${aws_instance.k3s.public_ip}/", "http://localhost:8080/"]
 logout_urls   = ["https://${aws_instance.k3s.public_ip}/", "http://localhost:8080/"]

  prevent_user_existence_errors = "ENABLED"
}

# 4. RBAC Groups (Roles for Portal & Employee VMs)
resource "aws_cognito_user_group" "roles" {
  for_each     = toset(["HR-Staff", "IT-Admin", "Role1", "Role2"])
  name         = each.value
  user_pool_id = aws_cognito_user_pool.main.id
  description  = "Innovatech RBAC group for ${each.value}"
}