output "vpc_id" {
  description = "Production VPC ID."
  value       = module.vpc.vpc_id
}

output "public_subnet_ids" {
  description = "Public subnet IDs for internet-facing resources."
  value       = module.vpc.public_subnet_ids
}

output "private_app_subnet_ids" {
  description = "Private application subnet IDs."
  value       = module.vpc.private_app_subnet_ids
}

output "private_data_subnet_ids" {
  description = "Private data subnet IDs."
  value       = module.vpc.private_data_subnet_ids
}

output "alb_dns_name" {
  description = "Application Load Balancer DNS name."
  value       = module.alb.alb_dns_name
}

output "alb_security_group_id" {
  description = "Security group ID assigned to the ALB."
  value       = module.alb.alb_security_group_id
}

output "app_security_group_id" {
  description = "Security group ID for application compute attached behind the ALB."
  value       = module.alb.app_security_group_id
}

output "target_group_arn" {
  description = "Target group ARN to attach compute resources or ECS services."
  value       = module.alb.target_group_arn
}

output "cloudfront_domain_name" {
  description = "CloudFront domain name when enabled."
  value       = try(module.cloudfront[0].domain_name, null)
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution ID when enabled."
  value       = try(module.cloudfront[0].distribution_id, null)
}
