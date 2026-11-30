output "k3s_public_ip" {
  value = aws_instance.k3s.public_ip
}

output "cognito_user_pool_id" {
  value = aws_cognito_user_pool.main.id
}

output "cognito_app_client_id" {
  value = aws_cognito_user_pool_client.portal.id
}

output "cognito_domain" {
  value = "https://${aws_cognito_user_pool_domain.main.domain}.auth.${var.aws_region}.amazoncognito.com"
}

output "employee_vm_instance_profile_name" {
  value = aws_iam_instance_profile.employee_vm.name
}