variable "aws_region" {
  description = "AWS region for the production stack."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name prefix."
  type        = string
  default     = "devops-ai"
}

variable "environment" {
  description = "Environment name."
  type        = string
  default     = "production"
}

variable "vpc_cidr" {
  description = "CIDR block for the production VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "Availability zones used by the stack."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets."
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "private_app_subnet_cidrs" {
  description = "CIDR blocks for private application subnets."
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
}

variable "private_data_subnet_cidrs" {
  description = "CIDR blocks for private data subnets."
  type        = list(string)
  default     = ["10.0.21.0/24", "10.0.22.0/24"]
}

variable "enable_nat_gateway" {
  description = "Whether to provision NAT gateway resources."
  type        = bool
  default     = true
}

variable "single_nat_gateway" {
  description = "Use a single NAT gateway across AZs."
  type        = bool
  default     = true
}

variable "enable_vpc_flow_logs" {
  description = "Enable VPC Flow Logs."
  type        = bool
  default     = true
}

variable "allowed_alb_ingress_cidrs" {
  description = "CIDRs allowed to reach the ALB."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "app_port" {
  description = "Backend application port behind the ALB."
  type        = number
  default     = 8000
}

variable "health_check_path" {
  description = "Application health check path."
  type        = string
  default     = "/health"
}

variable "enable_https" {
  description = "Whether to enable HTTPS on the ALB."
  type        = bool
  default     = false
}

variable "alb_certificate_arn" {
  description = "ACM certificate ARN for the ALB HTTPS listener."
  type        = string
  default     = null
}

variable "enable_alb_access_logs" {
  description = "Enable ALB access logging."
  type        = bool
  default     = false
}

variable "alb_access_logs_bucket" {
  description = "Bucket name for ALB access logs."
  type        = string
  default     = null
}

variable "enable_cloudfront" {
  description = "Whether to provision the CloudFront distribution."
  type        = bool
  default     = true
}

variable "cloudfront_aliases" {
  description = "Optional aliases for the CloudFront distribution."
  type        = list(string)
  default     = []
}

variable "cloudfront_certificate_arn" {
  description = "ACM certificate ARN in us-east-1 for CloudFront aliases."
  type        = string
  default     = null
}

variable "cloudfront_waf_web_acl_arn" {
  description = "Optional WAFv2 web ACL ARN for CloudFront."
  type        = string
  default     = null
}

variable "enable_cloudfront_logging" {
  description = "Whether to enable CloudFront logging."
  type        = bool
  default     = false
}

variable "cloudfront_logging_bucket_domain_name" {
  description = "S3 bucket domain name for CloudFront logs."
  type        = string
  default     = null
}
