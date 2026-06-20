output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "subnet_id" {
  description = "Public subnet ID"
  value       = aws_subnet.public.id
}

output "security_group_id" {
  description = "Backend security group ID"
  value       = aws_security_group.backend.id
}

output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.backend.id
}

output "instance_public_ip" {
  description = "EC2 instance public IP"
  value       = aws_instance.backend.public_ip
}

output "elastic_ip" {
  description = "Elastic IP address"
  value       = aws_eip.backend.public_ip
}

output "backend_url" {
  description = "Backend URL"
  value       = "http://${aws_eip.backend.public_ip}"
}

output "ssh_command" {
  description = "SSH command to connect to instance"
  value       = "ssh -i devops-ai-key.pem ec2-user@${aws_eip.backend.public_ip}"
}