resource "aws_instance" "k3s" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.small"
  subnet_id                   = data.terraform_remote_state.network.outputs.public_subnet_id
  vpc_security_group_ids      = [data.terraform_remote_state.network.outputs.k3s_security_group_id]
  iam_instance_profile        = aws_iam_instance_profile.k3s_node.name
  associate_public_ip_address = true

  # Enforce IMDSv2 (hardening against SSRF attacks)
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size = 20
    volume_type = "gp3"
    encrypted   = true
  }

  # Automated bootstrap: install tools + k3s + create hr-portal namespace
  user_data = <<-EOF
              #!/bin/bash
              set -e
              apt-get update -y
              apt-get install -y curl jq postgresql-client

              # Install k3s (lightweight Kubernetes)
              curl -sfL https://get.k3s.io | sh -

              # Wait for k3s API to be ready, then create our namespace
              until k3s kubectl get nodes >/dev/null 2>&1; do
                sleep 5
              done
              k3s kubectl create namespace hr-portal --dry-run=client -o yaml | k3s kubectl apply -f -
              EOF

  user_data_replace_on_change = true

  tags = {
    Name = "${var.project_name}-k3s-node"
  }
}