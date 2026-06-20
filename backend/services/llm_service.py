"""LLM Service for natural language processing and intent recognition."""

import hashlib
import json
import logging
import os
import re
from typing import Dict, List, Optional, Any
from anthropic import Anthropic
from openai import OpenAI

from core.feature_flags import get_feature_flags
from core.models import (
    Intent,
    DeploymentSpecification,
    AppType,
)
from services.cache_service import CacheService

logger = logging.getLogger(__name__)


class LLMService:
    """Service for natural language processing and intent recognition using Claude, ChatGPT, and OpenRouter."""

    def __init__(
        self,
        anthropic_api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        openrouter_api_key: Optional[str] = None,
        cache_service: Optional[Any] = None,
        default_provider: str = "openrouter",
        openrouter_model: Optional[str] = None
    ):
        """
        Initialize LLM Service with API clients.
        
        NOTE: All LLM calls now route through OpenRouter for consistency.
        Claude and OpenAI clients are kept for backward compatibility but not actively used.

        Args:
            anthropic_api_key: Anthropic API key (kept for compatibility, not used)
            openai_api_key: OpenAI API key (kept for compatibility, not used)
            openrouter_api_key: OpenRouter API key (defaults to env var) - PRIMARY API
            cache_service: Optional Redis cache service for response caching
            default_provider: Default LLM provider (always "openrouter" now)
            openrouter_model: Model to use with OpenRouter (defaults to env var OPENROUTER_MODEL)
        """
        self.anthropic_api_key = anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.openrouter_api_key = openrouter_api_key or os.getenv("OPENROUTER_API_KEY")
        flags = get_feature_flags()
        self.cache_service = cache_service if cache_service is not None else (CacheService() if flags.enable_redis else None)
        if self.cache_service:
            logger.info("LLMService initialized with cache support enabled.")
        else:
            logger.info("LLMService initialized without Redis cache support; direct LLM calls only.")
        self.default_provider = "openrouter"  # Force OpenRouter for all calls
        self.openrouter_model = openrouter_model or os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")

        # Initialize API clients (kept for backward compatibility)
        if self.anthropic_api_key:
            self.claude_client = Anthropic(api_key=self.anthropic_api_key)
        else:
            self.claude_client = None

        if self.openai_api_key:
            self.openai_client = OpenAI(api_key=self.openai_api_key)
        else:
            self.openai_client = None

        # Initialize OpenRouter client (PRIMARY - all calls route through this)
        if self.openrouter_api_key:
            self.openrouter_client = OpenAI(
                api_key=self.openrouter_api_key,
                base_url="https://openrouter.ai/api/v1"
            )
        else:
            self.openrouter_client = None
            print("⚠ WARNING: OPENROUTER_API_KEY not configured. LLM service will not work.")

        # Prompt templates
        self.intent_recognition_prompt = self._build_intent_recognition_prompt()
        self.deployment_spec_prompt = self._build_deployment_spec_prompt()
        self.template_generation_prompt = self._build_template_generation_prompt()

    def _build_intent_recognition_prompt(self) -> str:
        """Build prompt template for intent recognition."""
        return """You are an expert DevOps assistant that helps developers deploy applications to AWS.

Your task is to analyze the user's natural language command and extract structured deployment requirements.

Extract the following information:
1. Application type (nodejs, python, java, docker, static, serverless, go, rust, php, ruby, dotnet)
2. Target AWS services needed
3. Configuration preferences (region, instance type, database, etc.)
4. Any ambiguities or missing information

If the command is ambiguous or incomplete, identify what clarification is needed.

User command: {command}

Previous context: {context}

Respond in JSON format:
{{
    "app_type": "nodejs|python|java|docker|static|serverless|go|rust|php|ruby|dotnet",
    "target_services": ["ec2", "rds", "s3", "lambda", etc.],
    "configuration": {{
        "region": "us-east-1",
        "instance_type": "t2.micro",
        ...
    }},
    "is_ambiguous": true|false,
    "clarification_needed": "What database engine do you prefer?" or null
}}"""

    def _build_deployment_spec_prompt(self) -> str:
        """Build prompt template for deployment specification generation."""
        return """You are an expert DevOps assistant that creates complete AWS deployment specifications.

Given the user's intent, generate a complete deployment specification with all required AWS resources.

Intent:
{intent}

Generate a complete specification including:
1. All AWS resources needed (EC2, RDS, S3, Lambda, VPC, Security Groups, etc.)
2. Security configuration (IAM roles, security groups, encryption)
3. Monitoring configuration (CloudWatch alarms, dashboards, log groups)
4. Apply AWS best practices and default values for unspecified options

Respond in JSON format:
{{
    "resources": [
        {{
            "type": "ec2",
            "config": {{...}}
        }},
        ...
    ],
    "security_config": {{
        "iam_roles": [...],
        "security_groups": [...]
    }},
    "monitoring_config": {{
        "alarms": [...],
        "dashboards": [...]
    }},
    "estimated_cost": 50.0
}}"""

    def _build_template_generation_prompt(self) -> str:
        """Build prompt template for IaC template generation."""
        # This is a placeholder - actual prompts are built in _build_cloudformation_prompt and _build_terraform_prompt
        return ""

    def _hash_prompt(self, prompt: str) -> str:
        """Generate hash of prompt for caching."""
        return hashlib.sha256(prompt.encode()).hexdigest()

    async def _call_claude(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 4096
    ) -> str:
        """
        Call Claude API via OpenRouter.
        
        Note: This now routes through OpenRouter instead of direct Anthropic API.
        The Claude client setup is kept for backward compatibility but not used.

        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens in response

        Returns:
            Claude's response text via OpenRouter

        Raises:
            ValueError: If OpenRouter client is not initialized
        """
        # Route through OpenRouter instead of direct Anthropic API
        return await self._call_openrouter(prompt, system_prompt, max_tokens)

    async def _call_openai(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 4096
    ) -> str:
        """
        Call OpenAI ChatGPT API.

        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens in response

        Returns:
            ChatGPT's response text

        Raises:
            ValueError: If OpenAI client is not initialized
        """
        if not self.openai_client:
            raise ValueError("OpenAI API key not configured")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = self.openai_client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=messages,
            max_tokens=max_tokens
        )

        return response.choices[0].message.content

    async def _call_openrouter(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 4096
    ) -> str:
        """
        Call OpenRouter API.

        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens in response

        Returns:
            OpenRouter's response text

        Raises:
            ValueError: If OpenRouter client is not initialized
        """
        if not self.openrouter_client:
            raise ValueError("OpenRouter API key not configured")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        # Use model from environment variable
        model = os.getenv("OPENROUTER_MODEL", self.openrouter_model)

        response = self.openrouter_client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=max_tokens
        )

        return response.choices[0].message.content

    async def _call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        provider: Optional[str] = None,
        use_cache: bool = True
    ) -> str:
        """
        Call LLM with caching support.

        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            provider: LLM provider ("claude", "openai", or "openrouter"), defaults to default_provider
            use_cache: Whether to use response caching

        Returns:
            LLM response text
        """
        provider = provider or self.default_provider

        # Check cache if enabled
        if use_cache and self.cache_service:
            try:
                prompt_hash = self._hash_prompt(prompt)
                cached_response = await self.cache_service.get_cached_llm_response(prompt_hash)
                if cached_response:
                    logger.info("LLM cache hit for provider=%s.", provider)
                    return cached_response
                logger.info("LLM cache miss for provider=%s; calling upstream model.", provider)
            except Exception:
                logger.warning("LLM cache lookup failed; continuing without cached response.", exc_info=True)
                pass
        elif use_cache:
            logger.info("LLM cache bypassed because Redis-backed cache is not enabled.")

        # Call appropriate LLM
        if provider == "claude":
            response = await self._call_claude(prompt, system_prompt)
        elif provider == "openai":
            response = await self._call_openai(prompt, system_prompt)
        elif provider == "openrouter":
            response = await self._call_openrouter(prompt, system_prompt)
        else:
            raise ValueError(f"Unknown provider: {provider}")

        # Cache response if enabled
        if use_cache and self.cache_service:
            try:
                prompt_hash = self._hash_prompt(prompt)
                await self.cache_service.cache_llm_response(prompt_hash, response, ttl_seconds=3600)
                logger.info("LLM response stored in cache for provider=%s.", provider)
            except Exception:
                logger.warning("LLM cache write failed; response returned without cache persistence.", exc_info=True)
                pass

        return response

    def _strip_markdown_fences(self, text: str) -> str:
        """Remove markdown code-block fences if present."""
        text = text.strip()
        text = re.sub(r'^```(?:json)?\s*\n', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\n```\s*$', '', text)
        return text.strip()

    async def _try_parse_json_response(
        self,
        raw_response: str,
        prompt_for_repair: str,
        max_retries: int = 1,
    ) -> Dict[str, Any]:
        """
        Parse LLM JSON response with automatic fence-stripping and one-shot
        repair retry.  If the initial parse fails we send a follow-up prompt
        asking the LLM to return *only* valid JSON — no commentary, no
        markdown.
        """
        cleaned = self._strip_markdown_fences(raw_response)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as first_err:
            if max_retries <= 0:
                raise ValueError(f"LLM returned invalid JSON: {first_err}")
            repair_prompt = (
                f"Your previous response could not be parsed as JSON.\n"
                f"Parse error: {first_err}\n\n"
                f"Please return the SAME data as a single, valid JSON object.\n"
                f"Rules:\n"
                f"- NO markdown code fences (no ```json)\n"
                f"- NO explanatory text before or after the JSON\n"
                f"- ONLY the raw JSON object\n\n"
                f"Original request:\n{prompt_for_repair}"
            )
            logger.warning("LLM JSON parse failed, attempting repair retry.")
            repair_resp = await self._call_llm(repair_prompt, use_cache=False)
            repair_clean = self._strip_markdown_fences(repair_resp)
            try:
                return json.loads(repair_clean)
            except json.JSONDecodeError as repair_err:
                raise ValueError(
                    f"LLM returned invalid JSON even after repair prompt: {repair_err}\n"
                    f"Original response (first 500 chars): {raw_response[:500]}\n"
                    f"Repair response (first 500 chars): {repair_resp[:500]}"
                )

    async def process_command(
        self,
        command: str,
        context: Optional[List[Dict]] = None
    ) -> Intent:
        """
        Parse natural language command and extract structured intent.

        Args:
            command: User's natural language deployment command
            context: Previous conversation messages for multi-turn interactions

        Returns:
            Intent object with extracted deployment requirements

        Raises:
            ValueError: If LLM fails to process command
        """
        # Format context for prompt
        context_str = ""
        if context:
            context_str = "\n".join([
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context
            ])

        # Build prompt
        prompt = self.intent_recognition_prompt.format(
            command=command,
            context=context_str if context_str else "None"
        )

        # Call LLM with automatic JSON repair retry
        try:
            response = await self._call_llm(prompt)
            intent_data = await self._try_parse_json_response(response, prompt)

            # Validate required keys to fail fast with a clear message
            required_keys = {"app_type", "target_services", "configuration"}
            missing = required_keys - set(intent_data.keys())
            if missing:
                raise ValueError(f"LLM JSON missing required keys: {missing}")

            # Create Intent object
            intent = Intent(
                app_type=AppType(intent_data["app_type"]),
                target_services=intent_data["target_services"],
                configuration=intent_data["configuration"],
                is_ambiguous=intent_data.get("is_ambiguous", False),
                clarification_needed=intent_data.get("clarification_needed")
            )

            return intent

        except Exception as e:
            raise ValueError(f"Failed to process command: {str(e)}")

    async def generate_deployment_spec(
        self,
        intent: Intent
    ) -> DeploymentSpecification:
        """
        Generate complete deployment specification from intent.

        Args:
            intent: Parsed intent from user command

        Returns:
            DeploymentSpecification with all AWS resources configured

        Raises:
            ValueError: If LLM fails to generate specification
        """
        # Format intent for prompt
        intent_str = json.dumps({
            "app_type": intent.app_type.value,
            "target_services": intent.target_services,
            "configuration": intent.configuration
        }, indent=2)

        # Build prompt
        prompt = self.deployment_spec_prompt.format(intent=intent_str)

        # Call LLM with automatic JSON repair retry
        try:
            response = await self._call_llm(prompt)
            spec_data = await self._try_parse_json_response(response, prompt)

            # Validate required keys to fail fast with a clear message
            required_keys = {"resources", "security_config", "monitoring_config"}
            missing = required_keys - set(spec_data.keys())
            if missing:
                raise ValueError(f"LLM JSON missing required keys: {missing}")

            # Create DeploymentSpecification object
            spec = DeploymentSpecification(
                intent=intent,
                resources=spec_data["resources"],
                security_config=spec_data["security_config"],
                monitoring_config=spec_data["monitoring_config"],
                estimated_cost=spec_data.get("estimated_cost")
            )

            return spec

        except Exception as e:
            raise ValueError(f"Failed to generate deployment specification: {str(e)}")

    def _build_cloudformation_prompt(self, spec: DeploymentSpecification) -> str:
        """
        Build structured prompt for CloudFormation generation with best practices.
        
        Args:
            spec: Deployment specification
            
        Returns:
            Structured prompt for LLM
        """
        # Serialize spec to JSON for the prompt
        from core.intent_parser import IntentParser
        parser = IntentParser()
        spec_json = parser.serialize(spec)
        
        prompt = f"""You are an expert AWS CloudFormation architect. Generate a complete, production-ready CloudFormation YAML template based on the following deployment specification.

DEPLOYMENT SPECIFICATION:
{spec_json}

REQUIREMENTS:

1. TEMPLATE STRUCTURE:
   - Use AWSTemplateFormatVersion: "2010-09-09"
   - Include a descriptive Description field
   - Define Parameters for customization (Environment, ProjectName, etc.)
   - Define all Resources with proper dependencies
   - Include Outputs for important resource attributes

2. SECURITY BEST PRACTICES:
   - Apply least privilege principle for all IAM roles and policies
   - Configure security groups with minimal required access (no 0.0.0.0/0 for SSH unless explicitly required)
   - Enable encryption at rest for all data stores (RDS, S3, EBS)
   - Enable encryption in transit where applicable
   - Use AWS Secrets Manager or Parameter Store for sensitive data
   - Enable CloudTrail logging for audit trails
   - Configure VPC with private subnets for databases and internal services

3. COST OPTIMIZATION:
   - Use appropriate instance types (prefer t3/t4g for general workloads)
   - Enable auto-scaling where applicable
   - Configure lifecycle policies for S3 buckets
   - Use spot instances for non-critical workloads when appropriate
   - Set appropriate backup retention periods (7 days for RDS)
   - Use gp3 storage type instead of gp2 for better cost/performance

4. RESOURCE TAGGING:
   - Tag ALL resources with:
     * Name: ${{ProjectName}}-<ResourceName>
     * Environment: !Ref Environment
     * ManagedBy: DevOpsAI
     * AppType: {spec.intent.app_type.value}
     * CreatedAt: (use timestamp where supported)

5. HIGH AVAILABILITY & RELIABILITY:
   - Use Multi-AZ deployments for production databases
   - Configure automated backups with appropriate retention
   - Set up health checks for load balancers
   - Configure proper DependsOn relationships
   - Use DeletionPolicy: Snapshot for databases

6. MONITORING & LOGGING:
   - Enable detailed monitoring for EC2 instances
   - Configure CloudWatch log groups with retention policies
   - Set up CloudWatch alarms for critical metrics
   - Enable VPC Flow Logs for network monitoring

7. DOCUMENTATION:
   - Add detailed comments explaining each resource's purpose
   - Document any non-obvious configuration choices
   - Explain security group rules and their rationale
   - Include usage instructions in the Description

8. CLOUDFORMATION BEST PRACTICES:
   - Use intrinsic functions (Ref, GetAtt, Sub, Join) appropriately
   - Leverage Conditions for environment-specific resources
   - Use Mappings for region-specific AMIs or configurations
   - Ensure proper resource naming with Fn::Sub
   - Export important values for cross-stack references

GENERATE A COMPLETE, VALID CLOUDFORMATION YAML TEMPLATE.

The template should be production-ready, well-documented, secure, cost-optimized, and follow all AWS best practices. Include inline comments explaining each resource and configuration choice."""

        return prompt
    
    def _build_terraform_prompt(self, spec: DeploymentSpecification) -> str:
        """
        Build structured prompt for Terraform generation with best practices.
        
        Args:
            spec: Deployment specification
            
        Returns:
            Structured prompt for LLM
        """
        # Serialize spec to JSON for the prompt
        from core.intent_parser import IntentParser
        parser = IntentParser()
        spec_json = parser.serialize(spec)
        
        prompt = f"""You are an expert Terraform architect specializing in AWS infrastructure. Generate a complete, production-ready Terraform configuration based on the following deployment specification.

DEPLOYMENT SPECIFICATION:
{spec_json}

REQUIREMENTS:

1. TERRAFORM STRUCTURE:
   - Use terraform {{}} block with required_version constraint (>= 1.0)
   - Configure AWS provider with region and default tags
   - Configure S3 backend for remote state management
   - Define variables for customization (environment, project_name, region, etc.)
   - Define all resources with proper dependencies
   - Include outputs for important resource attributes
   - Use locals for computed values and DRY principles

2. STATE MANAGEMENT:
   - Configure S3 backend with:
     * Bucket for state storage
     * DynamoDB table for state locking
     * Encryption enabled
     * Versioning enabled
   - Use workspaces for environment separation

3. SECURITY BEST PRACTICES:
   - Apply least privilege principle for all IAM roles and policies
   - Configure security groups with minimal required access (no 0.0.0.0/0 for SSH unless explicitly required)
   - Enable encryption at rest for all data stores (RDS, S3, EBS)
   - Enable encryption in transit where applicable
   - Use AWS Secrets Manager or Parameter Store for sensitive data
   - Enable CloudTrail logging for audit trails
   - Configure VPC with private subnets for databases and internal services
   - Use aws_iam_policy_document data source for IAM policies

4. COST OPTIMIZATION:
   - Use appropriate instance types (prefer t3/t4g for general workloads)
   - Enable auto-scaling where applicable
   - Configure lifecycle rules for S3 buckets
   - Use spot instances for non-critical workloads when appropriate
   - Set appropriate backup retention periods (7 days for RDS)
   - Use gp3 storage type instead of gp2 for better cost/performance

5. RESOURCE TAGGING:
   - Use default_tags in the AWS provider for common tags:
     * ManagedBy = "DevOpsAI"
     * Environment = var.environment
     * Project = var.project_name
   - Add resource-specific tags:
     * Name = "${{var.project_name}}-<resource-name>"
     * AppType = "{spec.intent.app_type.value}"

6. HIGH AVAILABILITY & RELIABILITY:
   - Use multi_az = true for production databases
   - Configure automated backups with appropriate retention
   - Set up health checks for load balancers
   - Use depends_on for explicit dependencies
   - Configure lifecycle rules (prevent_destroy, create_before_destroy)

7. MONITORING & LOGGING:
   - Enable detailed monitoring for EC2 instances
   - Configure CloudWatch log groups with retention policies
   - Set up CloudWatch alarms for critical metrics
   - Enable VPC Flow Logs for network monitoring

8. DOCUMENTATION:
   - Add detailed comments explaining each resource's purpose
   - Document any non-obvious configuration choices
   - Explain security group rules and their rationale
   - Include variable descriptions
   - Add output descriptions

9. TERRAFORM BEST PRACTICES:
   - Use data sources for existing resources (AMIs, availability zones)
   - Leverage for_each instead of count for resource creation
   - Use dynamic blocks for repeated nested blocks
   - Separate concerns into modules where appropriate
   - Use terraform_remote_state for cross-stack references
   - Follow naming conventions: snake_case for resources and variables
   - Use consistent formatting (terraform fmt)
   - Validate with terraform validate

10. AWS PROVIDER BEST PRACTICES:
    - Use latest AWS provider version
    - Leverage aws_caller_identity data source for account info
    - Use aws_region data source for region info
    - Implement proper error handling with lifecycle blocks
    - Use aws_iam_policy_document for type-safe IAM policies

GENERATE A COMPLETE, VALID TERRAFORM CONFIGURATION.

The configuration should include:
1. terraform.tf - Terraform and provider configuration with S3 backend
2. variables.tf - Input variable definitions
3. main.tf - Main resource definitions
4. outputs.tf - Output value definitions

Combine all files into a single response with clear file separators like:

# ===== terraform.tf =====
<content>

# ===== variables.tf =====
<content>

# ===== main.tf =====
<content>

# ===== outputs.tf =====
<content>

The configuration should be production-ready, well-documented, secure, cost-optimized, and follow all Terraform and AWS best practices. Include inline comments explaining each resource and configuration choice."""

        return prompt
    
    def _extract_template_from_response(self, response: str, format: str) -> str:
        """
        Extract template code from LLM response, removing any markdown formatting.
        
        Args:
            response: Raw LLM response
            format: Template format ("cloudformation" or "terraform")
            
        Returns:
            Clean template code
        """
        # Remove markdown code blocks if present
        import re
        
        # Try to extract code from markdown code blocks
        if format == "cloudformation":
            # Look for yaml or cloudformation code blocks
            pattern = r'```(?:yaml|cloudformation)?\s*\n(.*?)\n```'
        else:  # terraform
            # Look for hcl or terraform code blocks
            pattern = r'```(?:hcl|terraform)?\s*\n(.*?)\n```'
        
        matches = re.findall(pattern, response, re.DOTALL | re.IGNORECASE)
        
        if matches:
            # If multiple code blocks found (e.g., separate Terraform files), join them
            if format == "terraform" and len(matches) > 1:
                return "\n\n".join(matches)
            else:
                return matches[0]
        
        # If no code blocks found, return the response as-is (might already be clean)
        return response.strip()

    async def generate_template(
        self,
        spec: DeploymentSpecification,
        format: str = "cloudformation"
    ) -> str:
        """
        Generate IaC template from deployment specification using LLM.
        
        Uses Claude or ChatGPT to generate infrastructure code based on
        the deployment specification. The LLM is prompted with:
        - Deployment requirements and resource specifications
        - AWS best practices for the target services
        - Security and cost optimization guidelines
        - Request for inline comments explaining each resource

        Args:
            spec: Complete deployment specification
            format: Template format ("cloudformation" or "terraform")

        Returns:
            Valid CloudFormation YAML or Terraform HCL string generated by LLM

        Raises:
            ValueError: If format is invalid or LLM fails to generate template
        """
        if format not in ["cloudformation", "terraform"]:
            raise ValueError(f"Invalid template format: {format}. Must be 'cloudformation' or 'terraform'")

        # Build structured prompt based on format
        if format == "cloudformation":
            prompt = self._build_cloudformation_prompt(spec)
        else:  # terraform
            prompt = self._build_terraform_prompt(spec)

        # Call LLM with higher token limit for template generation
        try:
            response = await self._call_llm(
                prompt, 
                use_cache=False,  # Don't cache template generation
            )
            
            # Extract clean template code from response
            template = self._extract_template_from_response(response, format)
            
            return template

        except Exception as e:
            raise ValueError(f"Failed to generate {format} template: {str(e)}")
