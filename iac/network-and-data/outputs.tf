output "vpc_id" {
  value = aws_vpc.main.id
}

output "public_subnet_id" {
  value = aws_subnet.public.id
}

output "private_subnet_ids" {
  value = [aws_subnet.private_1.id, aws_subnet.private_2.id]
}

output "k3s_security_group_id" {
  value = aws_security_group.k3s.id
}

output "rds_endpoint" {
  value = aws_rds_cluster.aurora.endpoint
}

output "rds_secret_arn" {
  description = "ARN of the AWS Secrets Manager secret holding the DB password"
  value       = aws_rds_cluster.aurora.master_user_secret[0].secret_arn
}