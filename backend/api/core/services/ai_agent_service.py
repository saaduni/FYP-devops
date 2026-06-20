"""
AI Agent Service - Powers intelligent decision-making for deployment agents.

Uses OpenRouter to make context-aware decisions at each agent step:
- Deployment planning
- Security validation
- Cost optimization
- Monitoring configuration
"""

import json
import os
import re
from typing import Dict, Any, Optional
from openai import OpenAI


# JSON only permits these characters after a backslash:
#   "  \\  /  b  f  n  r  t  uXXXX
# LLMs frequently emit C/Python-style escapes like \' or \v inside string
# values, which makes json.loads raise "Invalid \escape". This regex matches
# any backslash followed by something that isn't a legal JSON escape so we
# can drop the stray backslash and recover the document.
_INVALID_JSON_ESCAPE_RE = re.compile(r'\\([^"\\/bfnrtu])')


def _sanitize_invalid_json_escapes(raw: str) -> str:
    """Drop invalid ``\\X`` escapes from an LLM JSON payload.

    Example: ``"echo 'foo' }\\' > file"`` -> ``"echo 'foo' }' > file"``.
    We replace ``\\X`` with ``X`` rather than removing the character entirely,
    which matches the model's apparent intent (it usually meant the literal
    character that followed the backslash).
    """
    return _INVALID_JSON_ESCAPE_RE.sub(r'\1', raw)


class AIAgentService:
    """Service for AI-powered agent decision making via OpenRouter."""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None
    ):
        """
        Initialize AI Agent Service.
        
        Args:
            api_key: OpenRouter API key (defaults to env var)
            model: Model to use (defaults to env var OPENROUTER_MODEL or anthropic/claude-3.5-sonnet)
        """
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.model = model or os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
        
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY not configured")
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url="https://openrouter.ai/api/v1"
        )
    
    async def call_agent(
        self,
        agent_name: str,
        system_prompt: str,
        context: Dict[str, Any],
        response_format: str = "json",
        max_tokens: int = 800,
    ) -> Dict[str, Any]:
        """
        Call AI agent with context and get structured response.
        
        Args:
            agent_name: Name of the agent (for logging)
            system_prompt: System prompt defining agent role
            context: Context data for the agent
            response_format: Expected response format ("json" or "text")
            max_tokens: Maximum tokens in the response (default 800)
            
        Returns:
            Parsed JSON response from AI
        """
        # Build user message with context
        user_message = self._build_context_message(context)
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]
        
        print(f"[{agent_name}] Calling AI with {len(str(context))} chars of context (model: {self.model})...")
        
        last_error = None
        max_retries = 2
        
        for attempt in range(max_retries + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=max_tokens,
                    temperature=0.3,
                    extra_headers={
                        "HTTP-Referer": "https://opsynth.ai",
                        "X-Title": f"OpSynth {agent_name}"
                    }
                )
                
                if not response.choices:
                    if attempt < max_retries:
                        print(f"[{agent_name}] ⚠ No choices in response, retrying ({attempt + 1}/{max_retries})...")
                        import time
                        time.sleep(2)
                        continue
                    raise Exception(f"AI returned no choices after {max_retries + 1} attempts")
                
                content = response.choices[0].message.content
                finish_reason = response.choices[0].finish_reason or "unknown"
                
                if content is None:
                    if attempt < max_retries:
                        print(f"[{agent_name}] ⚠ Empty response (finish_reason={finish_reason}), retrying ({attempt + 1}/{max_retries})...")
                        import time
                        time.sleep(1)
                        continue
                    raise Exception(f"AI returned empty response after {max_retries + 1} attempts (finish_reason={finish_reason})")
                
                if response_format == "json":
                    # Extract JSON from markdown code blocks if present
                    if "```json" in content:
                        content = content.split("```json")[1].split("```")[0].strip()
                    elif "```" in content:
                        content = content.split("```")[1].split("```")[0].strip()

                    try:
                        result = json.loads(content)
                    except json.JSONDecodeError as decode_err:
                        # Common LLM failure: emits Python/JS-style escapes such
                        # as \' inside JSON strings, which json.loads rejects
                        # with "Invalid \\escape". Sanitize and retry once
                        # before falling back to the rule-based path so a
                        # single stray backslash doesn't waste an AI call.
                        if "Invalid \\escape" in str(decode_err) or "invalid \\escape" in str(decode_err):
                            sanitized = _sanitize_invalid_json_escapes(content)
                            if sanitized != content:
                                print(f"[{agent_name}] ⚠ Stripped invalid \\escape sequences and retrying parse")
                                result = json.loads(sanitized)
                            else:
                                raise
                        else:
                            raise
                    print(f"[{agent_name}] ✓ AI response parsed successfully")
                    return result
                else:
                    return {"response": content}
                    
            except json.JSONDecodeError as e:
                print(f"[{agent_name}] ✗ Failed to parse JSON: {e}")
                print(f"Raw response: {content}")
                raise Exception(f"AI returned invalid JSON: {str(e)}")
            except Exception as e:
                last_error = e
                if "empty response" not in str(e) or attempt >= max_retries:
                    print(f"[{agent_name}] ✗ AI call failed: {e}")
                    raise
    
    def _build_context_message(self, context: Dict[str, Any]) -> str:
        """Build formatted context message for AI."""
        return f"""Here is the context for your analysis:

{json.dumps(context, indent=2)}

Please analyze this information and provide your response in the requested JSON format."""
    
    # ═══════════════════════════════════════════════════════════════════
    # AGENT-SPECIFIC METHODS
    # ═══════════════════════════════════════════════════════════════════
    
    async def deployment_planner_decision(
        self,
        code_analysis: Dict[str, Any],
        deployment_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get deployment plan from AI based on code analysis.
        
        Returns:
            {
                "resource_order": ["ecr", "ecs_cluster", "iam_roles", ...],
                "dependencies": {"ecs_service": ["alb", "iam_roles"]},
                "estimated_duration": 180,
                "reasoning": "..."
            }
        """
        system_prompt = """You are an AWS deployment planner. Analyze the app and determine resource order.

RULES:
- ECS apps: ECR → Logs → Cluster → IAM → SG → ALB → Target Group → Task Def → Service
- Static sites: S3 → CloudFront
- EC2 apps: SG → IAM → EC2 → ALB

Return JSON:
{"resource_order": ["resource1", "resource2"], "dependencies": {"resource": ["dep1"]}, "estimated_duration": 180, "reasoning": "brief explanation"}"""
        
        # Minimize context - only send essential info
        context = {
            "framework": code_analysis.get("framework", "Unknown"),
            "deployment_type": deployment_config.get("deployment_type", "ecs_app"),
            "has_api": code_analysis.get("hasApiRoutes", False),
            "has_dynamic_routes": code_analysis.get("hasDynamicRoutes", False)
        }
        
        return await self.call_agent(
            agent_name="Deployment Planner",
            system_prompt=system_prompt,
            context=context
        )
    
    async def security_validation_decision(
        self,
        deployment_plan: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get security validation from AI.
        
        Returns:
            {
                "passed": true/false,
                "violations": ["critical issue 1", ...],
                "warnings": ["warning 1", ...],
                "security_score": 0-100,
                "reasoning": "..."
            }
        """
        system_prompt = """You are an AWS security expert. Validate deployment security.

CHECK:
- SSH (22), RDP (3389), DB ports (3306, 5432) NOT open to 0.0.0.0/0 (CRITICAL)
- HTTP (80), HTTPS (443) can be open for web apps (OK)
- IAM policies avoid wildcards (*) (WARNING)

SCORE: 100 - (20 * violations) - (5 * warnings)

Return JSON:
{"passed": true, "violations": [], "warnings": [], "security_score": 100, "reasoning": "brief"}"""
        
        context = {
            "resources": deployment_plan.get("resource_order", []),
            "framework": code_analysis.get("framework", "Unknown")
        }
        
        return await self.call_agent(
            agent_name="Security Agent",
            system_prompt=system_prompt,
            context=context
        )
    
    async def cost_optimization_decision(
        self,
        deployment_plan: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get cost estimate and optimization recommendations from AI.
        
        Returns:
            {
                "total_monthly_cost": 6.75,
                "breakdown": {"s3": 0.25, "cloudfront": 4.50, "route53": 0.50, "cloudwatch": 1.50},
                "recommendations": [{
                    "current": "...",
                    "suggested": "...",
                    "savings": 2.00,
                    "tradeoff": "..."
                }],
                "reasoning": "..."
            }
        """
        system_prompt = """You are an AWS cost optimizer. Estimate monthly costs.

PRICING (monthly):
- ECS Fargate: 0.25 vCPU + 0.5 GB = $9, 0.5 vCPU + 1 GB = $18, 1 vCPU + 2 GB = $36
- ALB: $22
- S3: $0.023/GB
- CloudFront: $0.085/GB transfer
- Route 53 hosted zone: ~$0.50
- CloudWatch dashboard: $3, alarms: $0.10 each

RULES:
- Use the actual resources in context. Do not default to ECS/ALB if the app is a static site.
- For static frontends, prefer S3 + CloudFront + Route 53 + ACM, and only include WAF if it is explicitly requested.
- Low traffic (<1000 req/day): 0.25 vCPU
- Medium (1000-10000): 0.5 vCPU
- High (>10000): 1 vCPU

Return JSON:
{"total_monthly_cost": 6.75, "breakdown": {"s3": 0.25, "cloudfront": 4.50, "route53": 0.50, "cloudwatch": 1.50}, "recommendations": [{"current": "CloudFront transfer tier", "suggested": "Enable caching and compression", "savings": 2.00, "tradeoff": "Lower origin traffic"}], "reasoning": "brief"}"""
        
        context = {
            "resources": deployment_plan.get("resource_order", []),
            "framework": code_analysis.get("framework", "Unknown")
        }
        
        return await self.call_agent(
            agent_name="Cost Optimizer",
            system_prompt=system_prompt,
            context=context
        )
    
    async def monitoring_configuration_decision(
        self,
        provisioned_resources: list,
        code_analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get monitoring configuration from AI.
        
        Returns:
            {
                "alarms": [{
                    "metric": "CPUUtilization",
                    "threshold": 80,
                    "reason": "..."
                }],
                "dashboard_widgets": ["cpu", "memory", "requests"],
                "log_retention_days": 7,
                "reasoning": "..."
            }
        """
        system_prompt = """You are a CloudWatch monitoring expert. Configure alarms.

THRESHOLDS:
- CPU/Memory: 80% (alert), 90% (critical)
- ALB 5xx: >10 in 5min
- ALB unhealthy: >0
- RDS connections: 80% of max

LOG RETENTION:
- Production: 30 days
- Dev: 7 days

Return JSON:
{"alarms": [{"metric": "CPUUtilization", "threshold": 80, "comparison": "GreaterThanThreshold", "evaluation_periods": 2, "reason": "brief"}], "dashboard_widgets": ["cpu", "memory"], "log_retention_days": 30, "reasoning": "brief"}"""
        
        context = {
            "resources": [r.get("type") for r in provisioned_resources],
            "framework": code_analysis.get("framework", "Unknown")
        }
        
        return await self.call_agent(
            agent_name="Monitoring Agent",
            system_prompt=system_prompt,
            context=context
        )
