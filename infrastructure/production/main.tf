locals {
  name_prefix = "${var.project_name}-${var.environment}"
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
    Stack       = "production"
  }
}

module "vpc" {
  source = "../modules/vpc"

  name                      = local.name_prefix
  environment               = var.environment
  vpc_cidr                  = var.vpc_cidr
  availability_zones        = var.availability_zones
  public_subnet_cidrs       = var.public_subnet_cidrs
  private_app_subnet_cidrs  = var.private_app_subnet_cidrs
  private_data_subnet_cidrs = var.private_data_subnet_cidrs
  enable_nat_gateway        = var.enable_nat_gateway
  single_nat_gateway        = var.single_nat_gateway
  enable_vpc_flow_logs      = var.enable_vpc_flow_logs
  tags                      = local.common_tags
}

module "alb" {
  source = "../modules/alb"

  name                = local.name_prefix
  environment         = var.environment
  vpc_id              = module.vpc.vpc_id
  public_subnet_ids   = module.vpc.public_subnet_ids
  target_port         = var.app_port
  health_check_path   = var.health_check_path
  ingress_cidrs       = var.allowed_alb_ingress_cidrs
  enable_https        = var.enable_https
  certificate_arn     = var.alb_certificate_arn
  access_logs_enabled = var.enable_alb_access_logs
  access_logs_bucket  = var.alb_access_logs_bucket
  tags                = local.common_tags
}

module "cloudfront" {
  count  = var.enable_cloudfront ? 1 : 0
  source = "../modules/cloudfront"

  name                       = local.name_prefix
  environment                = var.environment
  origin_domain_name         = module.alb.alb_dns_name
  aliases                    = var.cloudfront_aliases
  acm_certificate_arn        = var.cloudfront_certificate_arn
  waf_web_acl_arn            = var.cloudfront_waf_web_acl_arn
  enable_logging             = var.enable_cloudfront_logging
  logging_bucket_domain_name = var.cloudfront_logging_bucket_domain_name
  tags                       = local.common_tags
}
