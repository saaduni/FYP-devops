locals {
  common_tags = merge(
    {
      Name        = var.name
      Environment = var.environment
      ManagedBy   = "Terraform"
      Module      = "cloudfront"
    },
    var.tags,
  )
}

resource "aws_cloudfront_distribution" "this" {
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "${var.name} ${var.environment} distribution"
  default_root_object = var.default_root_object
  price_class         = var.price_class
  aliases             = var.aliases
  web_acl_id          = var.waf_web_acl_arn

  origin {
    domain_name = var.origin_domain_name
    origin_id   = "${var.name}-origin"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = var.origin_protocol_policy
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = "${var.name}-origin"
    viewer_protocol_policy = var.viewer_protocol_policy
    compress               = true
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD", "OPTIONS"]
    cache_policy_id        = coalesce(var.cache_policy_id, "658327ea-f89d-4fab-a63d-7e88639e58f6")
    origin_request_policy_id = coalesce(
      var.origin_request_policy_id,
      "88a5eaf4-2fd4-4709-b370-b4c650ea3fcf",
    )
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = var.acm_certificate_arn == null
    acm_certificate_arn            = var.acm_certificate_arn
    ssl_support_method             = var.acm_certificate_arn == null ? null : "sni-only"
    minimum_protocol_version       = var.acm_certificate_arn == null ? "TLSv1" : "TLSv1.2_2021"
  }

  dynamic "logging_config" {
    for_each = var.enable_logging && var.logging_bucket_domain_name != null ? [1] : []
    content {
      bucket = var.logging_bucket_domain_name
      prefix = var.logging_prefix
    }
  }

  tags = merge(local.common_tags, { Name = "${var.name}-cdn" })
}
