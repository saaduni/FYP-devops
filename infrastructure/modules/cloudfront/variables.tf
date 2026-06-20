variable "name" {
  description = "Name prefix for CloudFront resources."
  type        = string
}

variable "environment" {
  description = "Environment name used for tagging."
  type        = string
}

variable "origin_domain_name" {
  description = "Origin domain name, typically an ALB DNS name or S3 website endpoint."
  type        = string
}

variable "aliases" {
  description = "Alternate domain names (CNAMEs) for the distribution."
  type        = list(string)
  default     = []
}

variable "acm_certificate_arn" {
  description = "ACM certificate ARN in us-east-1 for custom aliases."
  type        = string
  default     = null
}

variable "waf_web_acl_arn" {
  description = "Optional WAFv2 web ACL ARN to associate."
  type        = string
  default     = null
}

variable "origin_protocol_policy" {
  description = "Protocol policy CloudFront uses to connect to the origin."
  type        = string
  default     = "https-only"
}

variable "viewer_protocol_policy" {
  description = "Viewer protocol policy for default cache behavior."
  type        = string
  default     = "redirect-to-https"
}

variable "price_class" {
  description = "CloudFront price class."
  type        = string
  default     = "PriceClass_100"
}

variable "default_root_object" {
  description = "Default root object for the distribution."
  type        = string
  default     = "index.html"
}

variable "enable_logging" {
  description = "Whether to enable CloudFront access logging."
  type        = bool
  default     = false
}

variable "logging_bucket_domain_name" {
  description = "S3 bucket domain name for CloudFront logs."
  type        = string
  default     = null
}

variable "logging_prefix" {
  description = "Prefix for CloudFront access logs."
  type        = string
  default     = "cloudfront"
}

variable "origin_request_policy_id" {
  description = "Optional existing origin request policy ID."
  type        = string
  default     = null
}

variable "cache_policy_id" {
  description = "Optional existing cache policy ID."
  type        = string
  default     = null
}

variable "tags" {
  description = "Additional tags applied to resources."
  type        = map(string)
  default     = {}
}
