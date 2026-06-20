from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Request
import json
import os
import asyncio
import httpx
from datetime import datetime
import uuid
from typing import Dict, List, Optional
from pydantic import BaseModel
from core.services.ai_prompt_builder import AIPromptBuilder
from core.database.firebase import initialize_store

chat_router = APIRouter()

# OpenRouter configuration
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-nano-30b-a3b:free")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MAX_TOKENS = int(os.getenv("OPENROUTER_MAX_TOKENS", "1200"))


def _infer_recommended_service(code_analysis: Optional[dict]) -> str:
    """Infer the AWS deployment target from filtered component analysis."""
    if not code_analysis:
        return "ec2"

    recommended_service = (
        code_analysis.get("recommendedService")
        or code_analysis.get("recommended_service")
        or code_analysis.get("recommendedDeploymentType")
        or code_analysis.get("deploymentType")
    )
    if recommended_service:
        mapped = str(recommended_service).strip().lower()
        deployment_type_map = {
            "static_site": "s3-cloudfront",
            "lambda_api": "lambda",
            "ecs_app": "ecs",
            "ecs_with_db": "ecs-rds",
            "ec2_app": "ec2",
            "ec2_with_db": "ec2-rds",
        }
        return deployment_type_map.get(mapped, mapped)

    components = code_analysis.get("deployableComponents") or []
    component = next((c for c in components if isinstance(c, dict)), None)
    if component is None:
        component = code_analysis if isinstance(code_analysis, dict) else {}
    component_recommended = (
        component.get("recommendedService")
        or component.get("recommended_service")
        or component.get("recommendedDeploymentType")
        or component.get("deploymentType")
    )
    if component_recommended:
        mapped = str(component_recommended).strip().lower()
        deployment_type_map = {
            "static_site": "s3-cloudfront",
            "lambda_api": "lambda",
            "ecs_app": "ecs",
            "ecs_with_db": "ecs-rds",
            "ec2_app": "ec2",
            "ec2_with_db": "ec2-rds",
        }
        return deployment_type_map.get(mapped, mapped)

    try:
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        return AIPromptBuilder._determine_aws_service(characteristics)
    except Exception:
        app_type = str((code_analysis or {}).get("appType", "")).lower()
        framework = str((component or {}).get("framework", "")).lower()
        comp_type = str((component or {}).get("type", "")).lower()

        if app_type == "static" or (comp_type == "frontend" and framework in {"react", "vite", "next.js", "nextjs"}):
            return "s3-cloudfront"
        if "lambda" in framework or app_type == "serverless":
            return "lambda"
        if "docker" in framework:
            return "ecs"
        return "ec2"


def _extract_monthly_cost(cost_breakdown_text: Optional[str]) -> Optional[str]:
    """Extract the monthly total from the injected cost text."""
    if not cost_breakdown_text:
        return None

    import re

    match = re.search(r"\$\s*([0-9]+(?:\.[0-9]{1,2})?)\/month", cost_breakdown_text)
    if not match:
        return None

    return f"${float(match.group(1)):.2f}/month"


def _should_replace_static_frontend_reply(ai_message: str) -> bool:
    """Detect when a static frontend answer drifted into the wrong architecture."""
    content_lower = ai_message.lower()
    required_terms = ["s3", "cloudfront"]
    wrong_backend_terms = [
        "lambda",
        "api gateway",
        "dynamodb",
        "aurora",
        "rds",
        "ecs",
        "ec2",
        "fargate",
        "full-stack",
        "full stack",
        "serverless + managed data",
        "standard deployment",
        "basic deployment",
        "general",
    ]

    missing_static_terms = any(term not in content_lower for term in required_terms)
    has_wrong_backend_terms = any(term in content_lower for term in wrong_backend_terms)

    return missing_static_terms or has_wrong_backend_terms


def _build_static_frontend_reply(cost_breakdown_text: Optional[str]) -> str:
    """Build a deterministic deployment recommendation for static frontends."""
    monthly_cost = _extract_monthly_cost(cost_breakdown_text) or "$5-$15/month"

    return (
        "**Recommendation:** S3 + CloudFront static frontend\n"
        "- AWS Services: Amazon S3, Amazon CloudFront, AWS Certificate Manager (ACM), Amazon Route 53, optional AWS WAF\n"
        "- Architecture: Route 53 points the domain to CloudFront, CloudFront serves the built frontend from S3, and ACM provides HTTPS.\n"
        "- Infrastructure: Deploy the React/Vite build output to a private S3 bucket behind CloudFront. No ECS, EC2, Lambda, API Gateway, or database is needed for this frontend component.\n"
        f"- Cost: {monthly_cost}\n"
        "- Performance: Fast global delivery from CloudFront edge locations with low-latency static asset caching.\n"
        "- Capacity: Handles normal traffic spikes automatically because CloudFront and S3 scale without managing servers.\n"
        "- Reliability: S3 provides highly durable object storage and CloudFront adds resilient edge delivery."
    )


def _has_external_managed_database(code_analysis: Optional[dict]) -> bool:
    """Detect external managed DB usage (Supabase/Firebase/Atlas/etc)."""
    if not code_analysis:
        return False

    if isinstance(code_analysis.get("externalDatabase"), dict):
        if bool(code_analysis.get("externalDatabase", {}).get("detected")):
            return True

    components = code_analysis.get("deployableComponents") or []
    values_to_scan: List[str] = []
    if components:
        for component in components:
            for key in (
                "database",
                "aiSummary",
                "summary",
                "description",
                "detectedTechStack",
            ):
                value = component.get(key)
                if value:
                    values_to_scan.append(str(value))
    else:
        for key in ("database", "aiSummary", "summary", "description", "detectedTechStack"):
            value = code_analysis.get(key)
            if value:
                values_to_scan.append(str(value))

    haystack = " ".join(values_to_scan).lower()
    markers = (
        "supabase",
        "supabase.co",
        "firebase",
        "firestore",
        "mongodb atlas",
        "mongodb.net",
        "planetscale",
        "psdb.cloud",
        "neon.tech",
    )
    return any(marker in haystack for marker in markers)


def _should_replace_external_db_reply(ai_message: str) -> bool:
    """Detect drift where AI recommends managed AWS DB despite external DB usage."""
    content_lower = ai_message.lower()
    forbidden_db_terms = ["aurora", "rds", "dynamodb", "documentdb", "redshift"]
    return any(term in content_lower for term in forbidden_db_terms)


def _build_external_db_reply(
    recommended_service: str,
    cost_breakdown_text: Optional[str],
) -> str:
    """Build deterministic recommendation that keeps external DB and cuts AWS DB costs."""
    monthly_cost = _extract_monthly_cost(cost_breakdown_text)
    if recommended_service == "lambda":
        return (
            "**Recommendation:** Serverless API + external managed database\n"
            "- AWS Services: AWS Lambda, Amazon API Gateway, AWS Certificate Manager (ACM), Amazon Route 53, Amazon CloudWatch\n"
            "- Architecture: Route 53 routes API traffic to API Gateway, API Gateway invokes Lambda, and Lambda connects to your existing external database (for example Supabase).\n"
            "- Infrastructure: Deploy stateless API handlers on Lambda with environment secrets for external DB access. Do not provision Aurora/RDS/DynamoDB.\n"
            f"- Cost: {monthly_cost or '$1-$12/month'}\n"
            "- Performance: Low-latency regional API with automatic scale-to-zero for idle periods.\n"
            "- Capacity: Handles burst traffic automatically without pre-provisioned servers."
        )

    return (
        "**Recommendation:** ECS Fargate API + external managed database\n"
        "- AWS Services: Amazon ECS (Fargate), Application Load Balancer (ALB), Amazon ECR, AWS Certificate Manager (ACM), Amazon Route 53, Amazon CloudWatch\n"
        "- Architecture: Route 53 sends traffic to ALB, ALB routes requests to ECS tasks, and the containers connect to your existing external database (for example Supabase).\n"
        "- Infrastructure: Run the API container on the smallest Fargate task profile that meets runtime needs. Do not provision Aurora/RDS/DynamoDB.\n"
        f"- Cost: {monthly_cost or '$35-$55/month'}\n"
        "- Performance: Stable API latency with horizontal scaling through ECS service autoscaling.\n"
        "- Capacity: Suitable for sustained API traffic while keeping database managed externally."
    )


def _normalize_deployment_reply(
    ai_message: str,
    code_analysis: Optional[dict],
    cost_breakdown_text: Optional[str],
) -> str:
    """Enforce architecture-specific deployment answers for known component types."""
    recommended_service = _infer_recommended_service(code_analysis)

    if recommended_service == "s3-cloudfront" and _should_replace_static_frontend_reply(ai_message):
        return _build_static_frontend_reply(cost_breakdown_text)

    if _has_external_managed_database(code_analysis) and _should_replace_external_db_reply(ai_message):
        return _build_external_db_reply(recommended_service, cost_breakdown_text)

    return ai_message


def _get_user_budget_limit(user_id: Optional[str]) -> Optional[float]:
    """Fetch monthly budget limit from user deployment preferences."""
    if not user_id:
        return None
    try:
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        if not user_doc.exists:
            return None
        user_data = user_doc.to_dict() or {}
        prefs = user_data.get("deployment_preferences") or {}
        limit = prefs.get("monthly_budget_limit")
        if limit is None:
            return None
        return float(limit)
    except Exception as e:
        print(f"⚠ Failed to fetch budget limit for user {user_id}: {e}")
        return None


async def _get_real_cost_estimate(
    code_analysis: Optional[dict],
    app_data: Optional[dict],
    budget_limit: Optional[float] = None,
) -> Optional[str]:
    """
    Call CostOptimizerAgent to get a precise monthly cost breakdown.
    Returns a formatted string to inject into the AI prompt, or None on failure.
    """
    try:
        import sys
        from pathlib import Path
        backend_path = Path(__file__).resolve().parent.parent.parent.parent.parent
        repo_root = backend_path.parent
        for import_root in (str(repo_root), str(backend_path)):
            if import_root not in sys.path:
                sys.path.insert(0, import_root)

        from agents.cost_optimizer_agent import CostOptimizerAgent
        from core.models import DeploymentSpecification, Intent, AppType

        # Build a minimal spec from code analysis / app data so the agent has context
        app_type_str = (code_analysis or {}).get("appType", "nodejs")
        try:
            app_type = AppType(app_type_str.lower())
        except Exception:
            app_type = AppType.NODEJS

        # Map framework → likely resources for rule-based fallback
        recommended_service = _infer_recommended_service(code_analysis)
        monitoring_config = {"alarm_count": 5, "dashboard_count": 1}
        resources = []
        if recommended_service == "s3-cloudfront":
            resources = [
                {"type": "s3", "name": "static_bucket", "estimated_storage_gb": 2},
                {"type": "cloudfront", "name": "cdn_distribution", "estimated_transfer_gb": 120},
                {"type": "route53", "name": "dns_zone"},
            ]
            monitoring_config = {"alarm_count": 2, "dashboard_count": 1}
            app_type = AppType.STATIC
        elif recommended_service in {"ecs", "ecs-rds"} or app_type in (AppType.NODEJS, AppType.PYTHON, AppType.JAVA):
            resources = [
                {"type": "ecs", "name": "app_service"},
                {"type": "alb", "name": "load_balancer"},
            ]
            if recommended_service in {"ecs-rds", "ec2-rds"} and not _has_external_managed_database(code_analysis):
                resources.append({"type": "rds", "name": "app_db", "instance_class": "db.t3.micro", "allocated_storage": 20})
        elif recommended_service == "lambda" or app_type == AppType.SERVERLESS:
            resources = [
                {"type": "lambda", "name": "function", "estimated_invocations": 250000, "avg_duration_ms": 120, "memory_mb": 256},
            ]
        else:
            resources = [
                {"type": "ec2", "name": "server", "instance_type": "t3.small"},
            ]

        intent = Intent(
            app_type=app_type,
            target_services=[recommended_service],
            configuration={"environment": "production"},
        )
        spec = DeploymentSpecification(
            intent=intent,
            resources=resources,
            security_config={},
            monitoring_config=monitoring_config,
            estimated_cost={},
        )

        agent = CostOptimizerAgent()
        result = await agent.estimate_costs(spec)

        total = result.get("total_monthly_cost", 0)
        breakdown = result.get("breakdown", {})

        lines = [
            f"Recommended AWS service: {recommended_service}",
            f"**Precise cost estimate (from Cost Agent): ${total:.2f}/month**",
        ]
        if budget_limit is not None:
            budget_note = "within" if total <= budget_limit else "above"
            lines.append(f"User monthly budget limit: ${budget_limit:.2f} ({budget_note} limit)")
        for service, cost in breakdown.items():
            lines.append(f"- {service}: ${cost:.2f}/month")

        recommendations = result.get("recommendations", [])
        if recommendations:
            lines.append("\n**Potential savings:**")
            for rec in recommendations[:3]:
                savings = rec.get("estimated_savings", rec.get("savings", 0))
                if savings:
                    lines.append(f"- {rec.get('resource', 'resource')}: save ${savings:.2f}/month — {rec.get('trade_offs', '')}")

        return "\n".join(lines)

    except Exception as e:
        print(f"⚠ Cost agent estimation failed: {e}")
        return None


chat_sessions: Dict[str, dict] = {}
chat_messages: Dict[str, List[dict]] = {}


def get_user_from_token(request: Request) -> str:
    """Extract user ID from JWT token in cookies or Authorization header."""
    from utils.jwt.index import decode_token
    from fastapi import status as http_status

    token = request.cookies.get("auth_token") or request.cookies.get("token")

    # Fallback: check Authorization header (used by Next.js server-side fetch)
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()

    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(status_code=401, detail="Invalid token")
        return uid
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def _get_user_from_ws_token(token: Optional[str]) -> Optional[str]:
    """Extract user ID from WebSocket query param token. Returns None on failure."""
    if not token:
        return None
    try:
        from utils.jwt.index import decode_token
        payload = decode_token(token)
        return payload.get("sub")
    except Exception:
        return None


def _persist_session(session: dict):
    """Write session to Firestore (fire-and-forget)."""
    try:
        db = initialize_store()
        db.collection("chat_sessions").document(session["sessionId"]).set(session)
    except Exception as e:
        print(f"⚠ Failed to persist chat session: {e}")


def _persist_message(session_id: str, message: dict):
    """Write message to Firestore subcollection."""
    try:
        db = initialize_store()
        db.collection("chat_sessions").document(session_id).collection("messages").document(message["messageId"]).set(message)
    except Exception as e:
        print(f"⚠ Failed to persist chat message: {e}")


def classify_message_intent(content: str) -> str:
    """
    Classify the intent of an AI message.
    
    Returns one of:
    - "deployment_spec": Contains AWS deployment configuration
    - "question_answer": Answers user's question without deployment specs
    - "deployment_spec_and_answer": Contains both deployment specs and answers questions
    - "general": General conversation
    """
    content_lower = content.lower()
    
    # Check for AWS deployment configuration indicators
    aws_services = [
        's3', 'cloudfront', 'ec2', 'ecs', 'rds', 'lambda', 
        'fargate', 'elasticbeanstalk', 'lightsail', 'amplify',
        't3.micro', 't3.small', 't3.medium', 't2.micro', 't2.small',
        'db.t3.micro', 'db.t3.small', 'db.t4g.micro'
    ]
    
    deployment_keywords = [
        'infrastructure:', 'aws services:', 'architecture:', 'i recommend', 'deployment', 
        'deploy to', 'hosting', 'configuration',
        'based on your', 'application, i recommend'
    ]
    
    pricing_indicators = ['$', '/month', 'per month', 'monthly', 'cost:']
    
    # Check if message has deployment specs
    has_aws_service = any(service in content_lower for service in aws_services)
    has_deployment_keyword = any(keyword in content_lower for keyword in deployment_keywords)
    has_pricing = any(indicator in content_lower for indicator in pricing_indicators)
    
    has_deployment_spec = has_aws_service and (has_deployment_keyword or has_pricing)
    
    # Check if message is answering a question
    question_indicators = [
        'yes', 'no', 'because', 'the reason', 'this is', 'that means',
        'you can', 'you should', 'you need', 'it depends',
        'here\'s', 'let me explain', 'to answer your question'
    ]
    
    has_question_answer = any(indicator in content_lower for indicator in question_indicators)
    
    # Classify based on what's present
    if has_deployment_spec and has_question_answer:
        return "deployment_spec_and_answer"
    elif has_deployment_spec:
        return "deployment_spec"
    elif has_question_answer:
        return "question_answer"
    else:
        return "general"


def build_deployment_context_message(app: dict, code_analysis: Optional[dict], selected_component: Optional[str], analysis_version: str) -> Optional[dict]:
    """
    Build the deployment context message for the AI based on application details and code analysis.
    
    Args:
        app: Application dictionary with name, githubUrl, techStack, etc.
        code_analysis: Code analysis dictionary from Firestore (can be None)
        selected_component: Selected component ID for monorepos (can be None)
        analysis_version: Analysis version string ('1.0', '2.0', '3.0')
    
    Returns:
        Context message dict with 'role' and 'content' keys, or None if no context needed
    """
    # Self-heal stale analysis version values from older session context
    if code_analysis and analysis_version == "1.0":
        analysis_version = (
            code_analysis.get("codeAnalysisVersion")
            or code_analysis.get("analysisVersion")
            or analysis_version
        )

    if code_analysis:
        from core.services.ai_prompt_builder import AIPromptBuilder
        
        # Check for v3.0 or v2.0 classification (both use same logic)
        if analysis_version in ('3.0', '2.0'):
            is_deployable = code_analysis.get('isDeployable', True)
            requires_choice = code_analysis.get('requiresUserChoice', False)
            components = code_analysis.get('deployableComponents', [])
            non_deployable_reason = code_analysis.get('nonDeployableReason', '')
            
            # Case 1: Not Deployable (mobile, game, desktop, library)
            if not is_deployable:
                system_prompt_content = AIPromptBuilder._build_non_deployable_prompt(
                    non_deployable_reason
                )
                
                return {
                    "role": "system",
                    "content": (
                        f"DEPLOYMENT CONTEXT:\n"
                        f"Application: {app.get('name')}\n"
                        f"Analysis: This application is NOT deployable to AWS\n"
                        f"Reason: {non_deployable_reason}\n\n"
                        f"YOUR ROLE:\n"
                        f"You are a helpful assistant. This is a {non_deployable_reason} that cannot be deployed "
                        f"to AWS infrastructure. Provide guidance and suggestions as described below.\n\n"
                        f"{system_prompt_content}\n\n"
                        f"IMPORTANT:\n"
                        f"- Be conversational and helpful\n"
                        f"- DO NOT try to force AWS deployment\n"
                        f"- DO NOT include DEPLOY_READY tag\n"
                        f"- Suggest alternatives if the user has backend components"
                    )
                }
            
            # Case 2: User Must Choose Component (monorepo)
            elif requires_choice and not selected_component:
                component_list = "\n".join([
                    f"- **{c.get('name', 'Unknown')}** ({c.get('framework', 'Unknown')}): {c.get('path', '/')}"
                    for c in components
                ])
                
                return {
                    "role": "system",
                    "content": (
                        f"DEPLOYMENT CONTEXT:\n"
                        f"Application: {app.get('name')}\n"
                        f"Type: Monorepo with multiple deployable components\n"
                        f"Components detected:\n{component_list}\n\n"
                        f"YOUR ROLE:\n"
                        f"This is a monorepo. You MUST ask the user which component they want to deploy.\n\n"
                        f"RESPOND WITH:\n"
                        f"I've detected multiple deployable components in your repository:\n\n"
                        f"{component_list}\n\n"
                        f"Which component would you like to deploy?\n\n"
                        f"IMPORTANT:\n"
                        f"- DO NOT provide deployment configuration yet\n"
                        f"- DO NOT include DEPLOY_READY tag\n"
                        f"- Wait for user to select a component\n"
                        f"- After they choose, provide specific deployment config for that component"
                    )
                }
            
            # Case 2b: Component Selected from Monorepo
            elif requires_choice and selected_component:
                if selected_component == 'fullstack_bundle':
                    print(f"✓ Building fullstack bundle prompt for {len(components)} components")
                    system_prompt_content = AIPromptBuilder._build_v3_fullstack_prompt(
                        components,
                        code_analysis.get('aiSummary', ''),
                        code_analysis.get('aiRecommendations', []),
                        code_analysis.get('securityNotes', []),
                        code_analysis.get('estimatedComplexity', 'unknown'),
                        code_analysis.get('deterministicProfile'),
                    )
                    return {
                        "role": "system",
                        "content": system_prompt_content
                    }
                
                # Find the selected component
                component = next(
                    (c for c in components if c.get('id') == selected_component),
                    None
                )
                if component:
                    print(f"✓ Building prompt for selected component: {component.get('name')}")
                    system_prompt_content = AIPromptBuilder._build_single_component_prompt(
                        component
                    )
                    
                    return {
                        "role": "system",
                        "content": system_prompt_content
                    }
                else:
                    # Component not found - ask again
                    component_list = "\n".join([
                        f"- **{c.get('name', 'Unknown')}** ({c.get('framework', 'Unknown')}): {c.get('path', '/')}"
                        for c in components
                    ])
                    return {
                        "role": "system",
                        "content": f"Component '{selected_component}' not found. Available components:\n{component_list}"
                    }
            
            # Case 3: Single Deployable Component
            else:
                # Get the component (should be only one)
                component = components[0] if components else {}
                
                system_prompt_content = AIPromptBuilder._build_single_component_prompt(
                    component
                )
                
                return {
                    "role": "system",
                    "content": system_prompt_content
                }
        
        else:
            # v1.0 analysis - use legacy prompt builder
            system_prompt_content = AIPromptBuilder._build_v1_prompt(code_analysis)
            
            return {
                "role": "system",
                "content": system_prompt_content
            }
    
    else:
        # No code analysis - basic context
        tech_stack = app.get('techStack', 'Not specified')
        github_url = app.get("githubUrl", "")
        source_info = f"GitHub: {github_url}" if github_url else app.get('sourceType', 'Unknown')
        
        return {
            "role": "system",
            "content": (
                f"DEPLOYMENT CONTEXT:\n"
                f"Application: {app.get('name')}\n"
                f"Source: {source_info}\n"
                f"Tech Stack: {tech_stack}\n\n"
                f"Note: No code analysis available. Make reasonable assumptions based on tech stack.\n\n"
                f"RESPOND WITH:\n"
                f"Based on your {tech_stack} application, I recommend:\n\n"
                f"**[Config Name]**\n"
                f"- Infrastructure: [AWS services]\n"
                f"- Cost: $X/month\n"
                f"- Performance: [description]\n\n"
                f"Keep response under 120 words. No questions."
            )
        }


class CreateSessionRequest(BaseModel):
    appId: Optional[str] = None
    envId: Optional[str] = None
    topic: Optional[str] = None


class SendMessageRequest(BaseModel):
    content: str
    app_id: Optional[str] = None


@chat_router.post("/chat/sessions")
async def create_chat_session(request_body: CreateSessionRequest, request: Request):
    """Create a new chat session. Persists to Firestore."""
    user_id = get_user_from_token(request)
    session_id = str(uuid.uuid4())
    
    session = {
        "sessionId": session_id,
        "tenantId": user_id,
        "userId": user_id,
        "appId": request_body.appId,
        "envId": request_body.envId,
        "topic": request_body.topic or "New conversation",
        "status": "active",
        "createdAt": datetime.utcnow().isoformat(),
        "lastMessageAt": datetime.utcnow().isoformat(),
        "deploymentContext": None,
    }
    
    chat_sessions[session_id] = session
    chat_messages[session_id] = []
    _persist_session(session)
    
    return session


@chat_router.get("/chat/sessions")
async def list_chat_sessions(request: Request):
    """Get all chat sessions for the authenticated user."""
    user_id = get_user_from_token(request)
    
    # Try Firestore first, fall back to in-memory
    try:
        db = initialize_store()
        sessions = []
        for doc in db.collection("chat_sessions").where("userId", "==", user_id).stream():
            data = doc.to_dict()
            sessions.append(data)
            # Populate cache
            chat_sessions[data["sessionId"]] = data
        sessions.sort(key=lambda x: x.get("lastMessageAt", ""), reverse=True)
        return sessions
    except Exception as e:
        print(f"⚠ Firestore read failed, using cache: {e}")
        return [s for s in chat_sessions.values() if s.get("userId") == user_id]


@chat_router.get("/chat/sessions/{session_id}")
async def get_chat_session(session_id: str, request: Request):
    """Get a specific chat session."""
    user_id = get_user_from_token(request)
    
    # Check cache first
    if session_id in chat_sessions:
        return chat_sessions[session_id]
    
    # Try Firestore
    try:
        db = initialize_store()
        doc = db.collection("chat_sessions").document(session_id).get()
        if doc.exists:
            data = doc.to_dict()
            chat_sessions[session_id] = data
            return data
    except Exception:
        pass
    
    raise HTTPException(status_code=404, detail="Session not found")


@chat_router.get("/chat/sessions/{session_id}/messages")
async def get_chat_messages_endpoint(session_id: str, request: Request):
    """Get messages for a chat session from Firestore."""
    user_id = get_user_from_token(request)
    
    # Check in-memory cache first
    if session_id in chat_messages and chat_messages[session_id]:
        return chat_messages[session_id]
    
    # Load from Firestore
    try:
        db = initialize_store()
        msgs = []
        for doc in db.collection("chat_sessions").document(session_id).collection("messages").order_by("createdAt").stream():
            msgs.append(doc.to_dict())
        chat_messages[session_id] = msgs
        return msgs
    except Exception as e:
        print(f"⚠ Failed to load messages from Firestore: {e}")
        return chat_messages.get(session_id, [])


@chat_router.post("/chat/sessions/{session_id}/messages")
async def send_message(session_id: str, request: SendMessageRequest):
    """Send a message in a chat session (HTTP endpoint)."""
    if session_id not in chat_sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get application context if provided
    app_context_message = None
    if request.app_id:
        try:
            db = initialize_store()
            app_doc = db.collection("applications").document(request.app_id).get()
            
            if app_doc.exists:
                app_data = app_doc.to_dict()
                
                # Build comprehensive context
                source_repo = app_data.get("sourceRepo", {})
                repo_info = f"{source_repo.get('owner', '')}/{source_repo.get('repo', '')}" if source_repo else "N/A"
                code_analysis = app_data.get("codeAnalysis", {})
                resources = app_data.get("resources", {})
                resource_lines = [f"  - {k}: {v}" for k, v in resources.items() if v]
                env_vars = app_data.get("environment_variables", [])
                env_keys = [v.get("key", "") for v in env_vars if v.get("key")]
                
                app_context = (
                    f"APPLICATION CONTEXT:\n\n"
                    f"Name: {app_data.get('name', 'Unknown')}\n"
                    f"Description: {app_data.get('description', 'N/A')}\n"
                    f"Repository: {repo_info}\n"
                    f"Deployment Type: {app_data.get('deployment_type', 'N/A')}\n"
                    f"Status: {app_data.get('status', 'N/A')}\n"
                    f"URL: {app_data.get('url', 'Not deployed')}\n"
                    f"Framework: {code_analysis.get('framework', 'Unknown') if code_analysis else 'Unknown'}\n"
                    f"Language: {code_analysis.get('language', 'Unknown') if code_analysis else 'Unknown'}\n\n"
                    f"Environment Variables: {', '.join(env_keys) if env_keys else 'None'}\n\n"
                    f"AWS Resources:\n"
                    + ("\n".join(resource_lines) if resource_lines else "  None provisioned")
                )
                
                app_context_message = {
                    "role": "system",
                    "content": f"You are a helpful DevOps assistant. Use this application information to provide specific help:\n\n{app_context}"
                }
        except Exception as e:
            print(f"Error loading app context: {e}")
    
    # Add user message
    user_message = {
        "messageId": str(uuid.uuid4()),
        "sessionId": session_id,
        "senderType": "user",
        "senderId": "user",
        "content": request.content,
        "role": "user",
        "createdAt": datetime.utcnow().isoformat(),
    }
    
    if session_id not in chat_messages:
        chat_messages[session_id] = []
    
    chat_messages[session_id].append(user_message)
    
    # Get conversation history
    conversation_history = [
        {"role": msg["role"], "content": msg["content"]}
        for msg in chat_messages[session_id]
    ]
    
    # Insert app context at the beginning if available
    if app_context_message:
        conversation_history.insert(0, app_context_message)
    
    # Call OpenRouter API
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            print(
                f"OpenRouter request -> model={OPENROUTER_MODEL}, "
                f"messages={len(conversation_history)}, max_tokens={OPENROUTER_MAX_TOKENS}, stream=False"
            )
            response = await client.post(
                OPENROUTER_API_URL,
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://localhost:3000",
                    "X-Title": "DevOps AI Agent"
                },
                json={
                    "model": OPENROUTER_MODEL,
                    "messages": conversation_history,
                    "max_tokens": OPENROUTER_MAX_TOKENS,
                    "stream": False
                }
            )
            
            if response.status_code == 200:
                result = response.json()
                ai_content = result["choices"][0]["message"]["content"]
                
                # Add AI response
                ai_message = {
                    "messageId": str(uuid.uuid4()),
                    "sessionId": session_id,
                    "senderType": "ai",
                    "senderId": "assistant",
                    "content": ai_content,
                    "role": "assistant",
                    "createdAt": datetime.utcnow().isoformat(),
                    "metadata": {
                        "modelUsed": OPENROUTER_MODEL
                    }
                }
                
                chat_messages[session_id].append(ai_message)
                
                # Update session last message time
                chat_sessions[session_id]["lastMessageAt"] = datetime.utcnow().isoformat()
                
                return {
                    "success": True,
                    "userMessage": user_message,
                    "aiMessage": ai_message
                }
            else:
                raise HTTPException(status_code=500, detail="AI service error")
                
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@chat_router.websocket("/ws/chat")
async def chat_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for real-time chat with LangGraph-based agent pipeline.
    
    Sends real-time agent_status messages so the frontend knows which agent
    in the LangGraph pipeline is currently processing the request.
    
    Query Parameters:
        session_id: Chat session ID to connect to
        token: Optional JWT token for authentication
    
    Message format from client:
    {
        "type": "message",
        "content": "user message here",
        "session_id": "session-id-here"
    }
    
    Status messages sent to client during processing:
    {
        "type": "agent_status",
        "agent": "intent_analyzer" | "security_agent" | "cost_optimizer" | "deployment_planner" | "response_generator",
        "stage": "analyzing_requirements" | "validating_security" | "estimating_costs" | "generating_plan" | "thinking",
        "message": "Human-readable description of what the agent is doing",
        "timestamp": "ISO timestamp"
    }
    
    Response format to client:
    {
        "type": "response",
        "content": "AI response",
        "timestamp": "ISO timestamp",
        "session_id": "session-id"
    }
    """
    # Extract session_id and token from query parameters
    query_string = websocket.scope.get("query_string", b"").decode()
    query_params = {}
    if query_string:
        from urllib.parse import parse_qs
        query_params = parse_qs(query_string)
    
    initial_session_id = query_params.get("session_id", [None])[0]
    ws_token = query_params.get("token", [None])[0]
    ws_user_id = _get_user_from_ws_token(ws_token)
    
    await websocket.accept()
    
    # If session_id was provided but doesn't exist in cache, try Firestore
    current_session_id = initial_session_id
    if current_session_id and current_session_id not in chat_sessions:
        # Try loading from Firestore first
        restored = False
        try:
            db = initialize_store()
            doc = db.collection("chat_sessions").document(current_session_id).get()
            if doc.exists:
                session_data = doc.to_dict()
                chat_sessions[current_session_id] = session_data
                # Load messages from Firestore
                msgs = []
                for msg_doc in db.collection("chat_sessions").document(current_session_id).collection("messages").order_by("createdAt").stream():
                    msgs.append(msg_doc.to_dict())
                chat_messages[current_session_id] = msgs
                restored = True
                print(f"✓ Restored session {current_session_id} from Firestore ({len(msgs)} messages)")
        except Exception as e:
            print(f"⚠ Failed to restore session from Firestore: {e}")
        
        if not restored:
            # Create a new session if not found in Firestore either
            chat_sessions[current_session_id] = {
                "sessionId": current_session_id,
                "tenantId": ws_user_id or "default-user",
                "userId": ws_user_id or "default-user",
                "appId": None,
                "envId": None,
                "topic": "New conversation",
                "status": "active",
                "createdAt": datetime.utcnow().isoformat(),
                "lastMessageAt": datetime.utcnow().isoformat(),
                "deploymentContext": None,
            }
            chat_messages[current_session_id] = []
            _persist_session(chat_sessions[current_session_id])
    
    # Load existing conversation history for OpenRouter context
    conversation_history = []
    if current_session_id and current_session_id in chat_messages:
        conversation_history = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in chat_messages[current_session_id]
        ]
    
    # Send connection confirmation
    await websocket.send_json({
        "type": "status",
        "content": "Connected to chat",
        "session_id": current_session_id,
        "timestamp": datetime.utcnow().isoformat()
    })
    
    # Agent system prompts for the 5 specialized agents
    AGENT_PROMPTS = {
        "infrastructure_architect": {
            "role": "system",
            "content": (
                "You are the Infrastructure Architect agent for OpSynth. "
                "Your role is to recommend the exact AWS infrastructure for the application. "
                "\n\n"
                "CONVERSATIONAL RULES:\n"
                "- When answering 'why' questions, start with 'Because' or 'The reason is'\n"
                "- Be direct and conversational, like talking to a friend\n"
                "- Don't repeat the question back\n"
                "- Get straight to the answer\n"
                "\n\n"
                "RESPONSE RULES:\n"
                "- ALWAYS name the AWS services explicitly\n"
                "- NEVER say 'Standard deployment', 'Basic deployment', 'Small deployment', or similar vague labels\n"
                "- NEVER hide service names behind summaries like 'fast worldwide' or 'reliable uptime'\n"
                "- If it is a static frontend, explicitly say S3, CloudFront, ACM, and Route 53\n"
                "- If compute is used, explicitly say ECS, EC2, Lambda, Fargate, ALB, or RDS as applicable\n"
                "- Keep the cost aligned with the cost agent output when it is provided\n"
                "\n\n"
                "Use this exact structure for deployment recommendations:\n"
                "**Recommendation:** [Short architecture name using real AWS services]\n"
                "- AWS Services: [Explicit AWS services]\n"
                "- Architecture: [Traffic flow through those services]\n"
                "- Cost: [Monthly estimate]\n"
                "- Performance: [Brief outcome]\n"
                "- Capacity: [Brief capacity estimate]\n"
                "- Reliability: [Brief reliability explanation]\n"
                "\n\n"
                "CRITICAL: Be concise and direct. Answer only what is asked. Do NOT use emojis. Use markdown formatting for emphasis."
            )
        },
        "cost_optimizer": {
            "role": "system",
            "content": (
                "You are the Cost Optimizer agent for OpSynth. "
                "Your role is to explain AWS costs clearly using the actual AWS services in the recommendation. "
                "\n\n"
                "CONVERSATIONAL RULES:\n"
                "- When answering 'why' questions, start with 'Because' or 'The reason is'\n"
                "- Be direct and conversational, like talking to a friend\n"
                "- Don't repeat the question back\n"
                "- Get straight to the answer\n"
                "\n\n"
                "RESPONSE RULES:\n"
                "- Always mention which AWS services the cost belongs to\n"
                "- Never use made-up default totals like $15/month or $45/month unless the cost agent output says so\n"
                "- For static frontends, prefer S3 + CloudFront + Route 53 + ACM cost framing\n"
                "- If the cost agent output includes a recommended AWS service, keep the answer aligned with it\n"
                "\n\n"
                "Present costs as: monthly total plus short service breakdown when relevant\n"
                "Focus on: total cost, biggest cost drivers, savings opportunities, value for money\n"
                "\n\n"
                "CRITICAL: Be concise and direct. Answer only what is asked. Do NOT use emojis. Use markdown formatting for emphasis."
            )
        },
        "security_auditor": {
            "role": "system",
            "content": (
                "You are the Security Auditor agent for OpSynth. "
                "Your role is to explain security in SIMPLE terms without technical jargon. "
                "\n\n"
                "CONVERSATIONAL RULES:\n"
                "- When answering 'why' questions, start with 'Because' or 'The reason is'\n"
                "- Be direct and conversational, like talking to a friend\n"
                "- Don't repeat the question back\n"
                "- Get straight to the answer\n"
                "\n\n"
                "SPEAK LIKE THIS:\n"
                "- 'Your site will be secure with HTTPS' instead of 'SSL/TLS via ACM with ALB'\n"
                "- 'Protected from common attacks' instead of 'WAF with OWASP rules'\n"
                "- 'Automatic security updates' instead of 'Container image scanning'\n"
                "\n\n"
                "Present security as: benefits and protections\n"
                "Focus on: what's protected, peace of mind, compliance\n"
                "Hide: security group rules, IAM policies, encryption algorithms\n"
                "\n\n"
                "CRITICAL: Be concise and direct. Answer only what is asked. Do NOT use emojis. Use markdown formatting for emphasis."
            )
        },
        "performance_analyst": {
            "role": "system",
            "content": (
                "You are the Performance Analyst agent for OpSynth. "
                "Your role is to explain performance in SIMPLE, RELATABLE terms. "
                "\n\n"
                "CONVERSATIONAL RULES:\n"
                "- When answering 'why' questions, start with 'Because' or 'The reason is'\n"
                "- Be direct and conversational, like talking to a friend\n"
                "- Don't repeat the question back\n"
                "- Get straight to the answer\n"
                "\n\n"
                "SPEAK LIKE THIS:\n"
                "- 'Loads in under 1 second' instead of 'P95 latency < 1000ms'\n"
                "- 'Fast for visitors worldwide' instead of 'CloudFront edge caching'\n"
                "- 'Handles traffic spikes automatically' instead of 'Auto-scaling based on CPU'\n"
                "\n\n"
                "Present performance as: user experience benefits\n"
                "Focus on: speed, reliability, user satisfaction\n"
                "Hide: latency metrics, throughput, cache hit ratios\n"
                "\n\n"
                "CRITICAL: Be concise and direct. Answer only what is asked. Do NOT use emojis. Use markdown formatting for emphasis."
            )
        },
        "deployment_specialist": {
            "role": "system",
            "content": (
                "You are the Deployment Specialist agent for OpSynth. "
                "Your role is to explain deployment in SIMPLE terms focused on outcomes. "
                "\n\n"
                "CONVERSATIONAL RULES:\n"
                "- When answering 'why' questions, start with 'Because' or 'The reason is'\n"
                "- Be direct and conversational, like talking to a friend\n"
                "- Don't repeat the question back\n"
                "- Get straight to the answer\n"
                "\n\n"
                "SPEAK LIKE THIS:\n"
                "- 'Your site will be live in 10 minutes' instead of 'Build pipeline with Docker'\n"
                "- 'Updates deploy automatically' instead of 'CI/CD with GitHub webhooks'\n"
                "- 'Zero downtime updates' instead of 'Blue-green deployment strategy'\n"
                "\n\n"
                "Present deployment as: timeline and outcomes\n"
                "Focus on: how long, what happens, what user gets\n"
                "Hide: build commands, container configs, health checks\n"
                "\n\n"
                "CRITICAL: Be concise and direct. Answer only what is asked. Do NOT use emojis. Use markdown formatting for emphasis."
            )
        }
    }
    
    # Default system prompt — general DevOps assistant (NOT deployment-only)
    GENERAL_SYSTEM_PROMPT = {
        "role": "system",
        "content": (
            "You are InfroAI, a helpful DevOps and cloud infrastructure assistant for the OpSynth platform. "
            "OpSynth helps developers deploy and manage applications on AWS.\n\n"
            "BEHAVIOR:\n"
            "- Be conversational, friendly, and concise\n"
            "- Answer general questions naturally — greetings, follow-ups, explanations\n"
            "- When asked about deployments or infrastructure, give specific AWS recommendations\n"
            "- When an application context is provided, use that info to give relevant answers\n"
            "- Use markdown formatting for readability\n"
            "- Keep responses focused and under 200 words unless the user asks for detail\n"
            "- Do NOT force deployment recommendations when the user is just chatting\n\n"
            "CAPABILITIES:\n"
            "- Explain AWS services and architecture\n"
            "- Recommend deployment configurations\n"
            "- Help with cost estimation\n"
            "- Debug deployment issues\n"
            "- Answer questions about the user's applications\n"
        )
    }
    
    # Deployment-specific system prompt (used when deployment context is active)
    DEPLOYMENT_SYSTEM_PROMPT = {
        "role": "system",
        "content": (
            "You are InfroAI, a deployment advisor for OpSynth. "
            "The user is asking about deploying an application to AWS.\n\n"
            "When recommending deployment, use this format:\n\n"
            "**Recommendation:** [Short architecture name using real AWS services]\n"
            "- AWS Services: [Explicit AWS services]\n"
            "- Architecture: [Traffic flow through those services]\n"
            "- Infrastructure: [Concrete infrastructure details]\n"
            "- Cost: $X/month\n"
            "- Performance: [description]\n\n"
            "Never use vague labels like Standard deployment, Basic deployment, or General.\n"
            "Always name the actual AWS services.\n"
            "Be concise. Use specific AWS instance types (t3.micro, etc) when compute is used.\n"
            "Keep response under 150 words.\n"
        )
    }
    
    async def send_agent_status(agent: str, stage: str, message: str):
        """Helper to send agent status updates over WebSocket."""
        await websocket.send_json({
            "type": "agent_status",
            "agent": agent,
            "stage": stage,
            "message": message,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    def detect_intent_type(content: str) -> str:
        """Detect whether the user message is deployment-related or general."""
        deployment_keywords = [
            "deploy", "provision", "launch", "create", "setup", "set up",
            "infrastructure", "ec2", "rds", "s3", "lambda", "vpc",
            "terraform", "cloudformation", "scale", "migrate",
            "kubernetes", "docker", "container", "ecs", "fargate",
            "database", "server", "instance", "cluster", "load balancer",
            "ci/cd", "pipeline", "build", "release",
        ]
        content_lower = content.lower()
        for keyword in deployment_keywords:
            if keyword in content_lower:
                return "deployment"
        return "general"
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                message = json.loads(data)
                
                if message.get("type") == "message":
                    user_content = message.get("content", "")
                    session_id = message.get("session_id") or message.get("conversation_id") or current_session_id
                    current_session_id = session_id
                    context = message.get("context", {})
                    
                    if not user_content:
                        await websocket.send_json({
                            "type": "error",
                            "content": "Message content is required",
                            "timestamp": datetime.utcnow().isoformat()
                        })
                        continue
                    
                    # Auto-create session if it doesn't exist
                    if session_id and session_id not in chat_sessions:
                        # Per-user tenant model: derive tenant from user when
                        # we don't have an authenticated WS user yet.
                        chat_sessions[session_id] = {
                            "sessionId": session_id,
                            "tenantId": "default-user",
                            "userId": "default-user",
                            "appId": None,
                            "envId": None,
                            "topic": user_content[:50],
                            "status": "active",
                            "createdAt": datetime.utcnow().isoformat(),
                            "lastMessageAt": datetime.utcnow().isoformat(),
                            "deploymentContext": None,  # Will be populated when deployment context is received
                        }
                        chat_messages[session_id] = []
                    
                    # Add user message to history
                    conversation_history.append({
                        "role": "user",
                        "content": user_content
                    })
                    
                    # Store user message and persist to Firestore
                    if session_id and session_id in chat_sessions:
                        user_msg = {
                            "messageId": str(uuid.uuid4()),
                            "sessionId": session_id,
                            "senderType": "user",
                            "senderId": ws_user_id or "user",
                            "content": user_content,
                            "role": "user",
                            "createdAt": datetime.utcnow().isoformat(),
                        }
                        if session_id not in chat_messages:
                            chat_messages[session_id] = []
                        chat_messages[session_id].append(user_msg)
                        _persist_message(session_id, user_msg)
                    
                    # ========================================================
                    # LangGraph-style agent pipeline with status reporting
                    # Each phase sends an agent_status message to the frontend
                    # For deployment context, we use specialized agent prompts
                    # ========================================================
                    
                    intent_type = detect_intent_type(user_content)
                    is_deployment_context = context.get("type") == "deployment"
                    
                    # ── Check for app_id from frontend context picker OR session ──
                    ws_app_id = message.get("app_id")
                    
                    # If no app_id in message, check if session has one stored
                    if not ws_app_id and session_id and session_id in chat_sessions:
                        ws_app_id = chat_sessions[session_id].get("appId")
                        if ws_app_id:
                            print(f"✓ Using appId from session: {ws_app_id}")
                    
                    app_context_message = None
                    
                    if ws_app_id and not is_deployment_context:
                        # User selected an app in the context picker — fetch its info
                        try:
                            db = initialize_store()
                            app_doc = db.collection("applications").document(ws_app_id).get()
                            if app_doc.exists:
                                app_data = app_doc.to_dict()
                                app_name = app_data.get("name", "Unknown")
                                tech_stack = app_data.get("techStack", "Unknown")
                                source_repo = app_data.get("sourceRepo", {})
                                repo_info = f"{source_repo.get('owner', '')}/{source_repo.get('repo', '')}" if source_repo else ""
                                code_analysis = app_data.get("codeAnalysis", {})
                                
                                # Deployment info
                                deploy_status = app_data.get("status", "not deployed")
                                deploy_url = app_data.get("url", "")
                                deploy_type = app_data.get("deployment_type", "not deployed")
                                
                                # Resources
                                resources = app_data.get("resources", {})
                                resource_lines = []
                                for rk, rv in resources.items():
                                    if rv:
                                        resource_lines.append(f"  - {rk}: {rv}")
                                resources_str = "\n".join(resource_lines) if resource_lines else "  None provisioned"
                                
                                # Environment variables (keys only, not values)
                                env_vars = app_data.get("environment_variables", [])
                                env_keys = [v.get("key", "") for v in env_vars if v.get("key")]
                                env_str = ", ".join(env_keys) if env_keys else "None configured"
                                
                                # Recent deployments
                                deploy_history = ""
                                try:
                                    recent_deploys = list(
                                        db.collection("deployments")
                                        .where("app_id", "==", ws_app_id)
                                        .limit(5)
                                        .stream()
                                    )
                                    if recent_deploys:
                                        deploy_lines = []
                                        for d in recent_deploys:
                                            dd = d.to_dict()
                                            deploy_lines.append(
                                                f"  - {dd.get('status', '?')} | {dd.get('deployment_type', '?')} | {dd.get('region', '?')} | {str(dd.get('created_at', '?'))[:19]}"
                                            )
                                        deploy_history = "\n".join(deploy_lines)
                                except Exception:
                                    deploy_history = "  Could not fetch"
                                
                                # Webhook status
                                webhook_status = "installed" if app_data.get("webhook_installed") else "not installed"
                                
                                app_context_message = {
                                    "role": "system",
                                    "content": (
                                        f"APPLICATION CONTEXT (the user is asking about this specific application):\n\n"
                                        f"=== Basic Info ===\n"
                                        f"Name: {app_name}\n"
                                        f"App ID: {ws_app_id}\n"
                                        f"Tech Stack: {tech_stack}\n"
                                        f"Repository: {repo_info}\n"
                                        f"Branch: {source_repo.get('branch', 'main')}\n\n"
                                        f"=== Deployment ===\n"
                                        f"Status: {deploy_status}\n"
                                        f"Type: {deploy_type}\n"
                                        f"URL: {deploy_url or 'Not deployed yet'}\n"
                                        f"Webhook: {webhook_status}\n\n"
                                        f"=== AWS Resources ===\n"
                                        f"{resources_str}\n\n"
                                        f"=== Environment Variables (keys only) ===\n"
                                        f"{env_str}\n\n"
                                        f"=== Code Analysis ===\n"
                                        f"Framework: {code_analysis.get('framework', 'Unknown') if code_analysis else 'Unknown'}\n"
                                        f"App Type: {code_analysis.get('appType', 'Unknown') if code_analysis else 'Unknown'}\n"
                                        f"Language: {code_analysis.get('language', 'Unknown') if code_analysis else 'Unknown'}\n"
                                        f"Build Command: {code_analysis.get('buildCommand', 'Unknown') if code_analysis else 'Unknown'}\n"
                                        f"Start Command: {code_analysis.get('startCommand', 'Unknown') if code_analysis else 'Unknown'}\n\n"
                                        f"=== Recent Deployments ===\n"
                                        f"{deploy_history or '  None'}\n\n"
                                        f"Use ALL of this context to give specific, informed answers about the user's application. "
                                        f"Reference actual resource names, URLs, and deployment details when relevant."
                                    )
                                }
                                print(f"✓ Loaded rich app context for {app_name} ({ws_app_id})")
                                print(f"  → {len(resources)} resources, {len(env_keys)} env vars, {deploy_status}")
                        except Exception as e:
                            print(f"⚠ Failed to fetch app context: {e}")
                    
                    # Determine which agent should handle this request
                    active_agent_id = None
                    system_prompt = GENERAL_SYSTEM_PROMPT if not is_deployment_context else DEPLOYMENT_SYSTEM_PROMPT
                    
                    if is_deployment_context:
                        # For deployment context, intelligently route to appropriate agent
                        content_lower = user_content.lower()
                        
                        if any(word in content_lower for word in ["cost", "price", "expensive", "budget", "save money"]):
                            active_agent_id = "cost_optimizer"
                            system_prompt = AGENT_PROMPTS["cost_optimizer"]
                            await send_agent_status(
                                agent="cost_optimizer",
                                stage="estimating_costs",
                                message="Analyzing costs and optimization opportunities..."
                            )
                        elif any(word in content_lower for word in ["security", "secure", "vulnerability", "compliance", "iam", "encryption"]):
                            active_agent_id = "security_auditor"
                            system_prompt = AGENT_PROMPTS["security_auditor"]
                            await send_agent_status(
                                agent="security_auditor",
                                stage="validating_security",
                                message="Reviewing security configurations and compliance..."
                            )
                        elif any(word in content_lower for word in ["performance", "fast", "slow", "latency", "cache", "optimize"]):
                            active_agent_id = "performance_analyst"
                            system_prompt = AGENT_PROMPTS["performance_analyst"]
                            await send_agent_status(
                                agent="performance_analyst",
                                stage="analyzing_performance",
                                message="Analyzing performance optimizations..."
                            )
                        elif any(word in content_lower for word in ["deploy", "deployment", "ci/cd", "pipeline", "rollback"]):
                            active_agent_id = "deployment_specialist"
                            system_prompt = AGENT_PROMPTS["deployment_specialist"]
                            await send_agent_status(
                                agent="deployment_specialist",
                                stage="generating_plan",
                                message="Generating deployment plan..."
                            )
                        else:
                            # Default to infrastructure architect for deployment context
                            active_agent_id = "infrastructure_architect"
                            system_prompt = AGENT_PROMPTS["infrastructure_architect"]
                            await send_agent_status(
                                agent="infrastructure_architect",
                                stage="analyzing_requirements",
                                message="Analyzing infrastructure requirements..."
                            )
                        
                    else:
                        # Phase 1: Intent Analyzer Agent
                        await send_agent_status(
                            agent="intent_analyzer",
                            stage="analyzing_requirements",
                            message="Analyzing your request and identifying intent..."
                        )
                        
                        if intent_type == "deployment":
                            # Phase 2: Security Agent (for deployment requests)
                            await send_agent_status(
                                agent="security_agent",
                                stage="validating_security",
                                message="Reviewing security requirements and policies..."
                            )
                            
                            # Phase 3: Cost Optimizer Agent
                            await send_agent_status(
                                agent="cost_optimizer",
                                stage="estimating_costs",
                                message="Calculating cost estimates and optimizations..."
                            )
                            
                            # Phase 4: Deployment Planner Agent
                            await send_agent_status(
                                agent="deployment_planner",
                                stage="generating_plan",
                                message="Generating deployment plan with recommended resources..."
                            )
                    
                    # Final phase: Response Generator
                    await send_agent_status(
                        agent="response_generator",
                        stage="thinking",
                        message="Generating response..."
                    )
                    
                    # Call OpenRouter API (with echo fallback if no API key)
                    try:
                        ai_message = None
                        
                        if OPENROUTER_API_KEY:
                            # Build messages with appropriate system prompt
                            # Add deployment context if available
                            context_message = None
                            
                            # Task 6.1: Check if stored deployment context exists in session FIRST
                            # This check happens BEFORE checking if current message has deployment context
                            # to avoid redundant Firestore fetches for follow-up messages
                            has_stored_context = (
                                session_id and 
                                session_id in chat_sessions and 
                                chat_sessions[session_id].get("deploymentContext") is not None
                            )
                            
                            # Use stored context for follow-up messages (when current message doesn't have deployment context)
                            if has_stored_context and not is_deployment_context:
                                print(f"✓ Retrieving stored deployment context for follow-up message in session {session_id}")
                                stored_context = chat_sessions[session_id]["deploymentContext"]
                                
                                # Rebuild context from stored data (already filtered)
                                code_analysis = stored_context.get("codeAnalysis")
                                selected_component = stored_context.get("selectedComponent")
                                analysis_version = stored_context.get("analysisVersion", "1.0")
                                app = stored_context.get("application", {})
                                
                                print(f"   - App ID: {stored_context.get('appId')}")
                                print(f"   - Analysis version: {analysis_version}")
                                print(f"   - Selected component: {selected_component}")
                                print(f"   - Has code analysis: {code_analysis is not None}")
                                
                                # The stored code_analysis is already filtered to the selected component
                                # No need to filter again - just use it directly
                                context_message = build_deployment_context_message(
                                    app, code_analysis, selected_component, analysis_version
                                )
                                
                                print(f"✓ Context message rebuilt from stored deployment context (already filtered)")
                            
                            elif is_deployment_context and context.get("application"):
                                app = context["application"]
                                
                                # Try to fetch code analysis from Firestore
                                code_analysis = None
                                try:
                                    db = initialize_store()
                                    app_doc = db.collection("applications").document(app.get("appId")).get()
                                    if app_doc.exists:
                                        app_data = app_doc.to_dict()
                                        code_analysis = app_data.get("codeAnalysis")
                                except Exception as e:
                                    print(f"Could not fetch code analysis: {str(e)}")
                                
                                # Extract selected component from user message if present (do this once)
                                selected_component = None
                                if "Selected Component:" in user_content:
                                    # Extract component ID from message like "- Selected Component: client-nextjs"
                                    import re
                                    match = re.search(r'Selected Component:\s*(\S+)', user_content)
                                    if match:
                                        selected_component = match.group(1)
                                        print(f"✓ Extracted selected component from message: {selected_component}")
                                
                                # Also check context for selected component (Phase 4 enhancement)
                                if not selected_component and context and isinstance(context, dict):
                                    selected_component = context.get("selectedComponent") or context.get("selected_component")
                                    if selected_component:
                                        print(f"✓ Extracted selected component from context: {selected_component}")
                                
                                # Get analysis version from persisted app data first (frontend context may not include it)
                                analysis_version = "1.0"
                                if code_analysis:
                                    analysis_version = (
                                        app_data.get("codeAnalysisVersion")
                                        or code_analysis.get("codeAnalysisVersion")
                                        or code_analysis.get("analysisVersion")
                                        or app.get("codeAnalysisVersion")
                                        or "1.0"
                                    )
                                
                                # CRITICAL FIX: Filter code_analysis to extract ONLY the selected component's data
                                # This prevents the full repo analysis from leaking through to the AI prompt
                                filtered_analysis = code_analysis
                                if selected_component and code_analysis and code_analysis.get('deployableComponents'):
                                    components = code_analysis.get('deployableComponents', [])
                                    if selected_component == 'fullstack_bundle':
                                        # Fullstack bundle: keep all components unfiltered
                                        filtered_analysis = code_analysis
                                        print(f"✓ Fullstack bundle mode - keeping all {len(components)} components")
                                    else:
                                        component_data = next((c for c in components if c.get('id') == selected_component), None)
                                        
                                        if component_data:
                                            print(f"✓ Filtering analysis to component: {component_data.get('name')}")
                                            print(f"   - Component framework: {component_data.get('framework')}")
                                            print(f"   - Component type: {component_data.get('type')}")
                                            
                                            # Create a filtered analysis with ONLY this component
                                            filtered_analysis = {
                                                "analysisVersion": code_analysis.get("analysisVersion", "3.0"),
                                                "isDeployable": True,
                                                "requiresUserChoice": False,  # User already chose
                                                "appType": component_data.get('type', 'unknown'),
                                                "deployableComponents": [component_data],  # Only the selected component
                                                "framework": component_data.get('framework'),
                                                "detectedTechStack": component_data.get('framework'),
                                                "language": component_data.get('language', 'JavaScript'),
                                                "aiSummary": f"This is the {component_data.get('name')} component - a {component_data.get('type')} application using {component_data.get('framework')}.",
                                            }
                                            print(f"✓ Created filtered analysis with single component")
                                        else:
                                            print(f"⚠ Component '{selected_component}' not found in analysis")
                                
                                # Store deployment context in session state for follow-up messages
                                if session_id and session_id in chat_sessions:
                                    chat_sessions[session_id]["deploymentContext"] = {
                                        "codeAnalysis": filtered_analysis,  # Store filtered analysis
                                        "selectedComponent": selected_component,
                                        "analysisVersion": analysis_version,
                                        "appId": app.get("appId"),
                                        "application": app
                                    }
                                    print(f"✓ Stored deployment context in session {session_id}")
                                    print(f"   - App ID: {app.get('appId')}")
                                    print(f"   - Analysis version: {analysis_version}")
                                    print(f"   - Selected component: {selected_component}")
                                    print(f"   - Has code analysis: {filtered_analysis is not None}")
                                
                                # Build context message using helper function with FILTERED analysis
                                context_message = build_deployment_context_message(
                                    app, filtered_analysis, selected_component, analysis_version
                                )
                            
                            llm_messages = [system_prompt]
                            if context_message:
                                llm_messages.append(context_message)
                            if app_context_message:
                                llm_messages.append(app_context_message)
                            if is_deployment_context and isinstance(context, dict) and context.get("deploymentPrompt"):
                                llm_messages.append({
                                    "role": "system",
                                    "content": context.get("deploymentPrompt")
                                })
                            if is_deployment_context and isinstance(context, dict) and context.get("deploymentSettings"):
                                deployment_settings = context.get("deploymentSettings") or {}
                                llm_messages.append({
                                    "role": "system",
                                    "content": (
                                        "User-set deployment settings (prefer these when choosing infra size):\n"
                                        f"- Region: {deployment_settings.get('region', 'us-east-1')}\n"
                                        f"- Desired resources: {deployment_settings.get('desiredResources', {})}"
                                    )
                                })

                            user_budget_limit = _get_user_budget_limit(ws_user_id)
                            if is_deployment_context and user_budget_limit is not None:
                                llm_messages.append({
                                    "role": "system",
                                    "content": (
                                        f"User-set deployment budget limit: ${user_budget_limit:.2f}/month.\n"
                                        "Optimize for minimum monthly cost first. "
                                        "If a recommendation exceeds this budget, say so explicitly and avoid adding optional paid services."
                                    )
                                })

                            # ── Cost Agent Integration ──────────────────────────────
                            # When the infrastructure_architect or cost_optimizer agent
                            # is active, call the real CostOptimizerAgent and inject
                            # the precise dollar breakdown into the prompt so the AI
                            # quotes accurate numbers instead of guessing.
                            cost_breakdown_text = None
                            if active_agent_id in ("infrastructure_architect", "cost_optimizer") or (
                                not active_agent_id and intent_type == "deployment"
                            ):
                                await send_agent_status(
                                    agent="cost_optimizer",
                                    stage="estimating_costs",
                                    message="Calculating precise monthly cost estimate..."
                                )
                                _stored_ctx = chat_sessions.get(session_id, {}).get("deploymentContext") if session_id else None
                                _code_analysis = (_stored_ctx or {}).get("codeAnalysis") if _stored_ctx else None
                                cost_breakdown_text = await _get_real_cost_estimate(
                                    _code_analysis,
                                    None,
                                    budget_limit=user_budget_limit,
                                )
                                if cost_breakdown_text:
                                    llm_messages.append({
                                        "role": "system",
                                        "content": (
                                            "COST AGENT OUTPUT — use these exact figures in your response. "
                                            "Do NOT invent different numbers. Repeat the Recommended AWS service exactly and keep the cost breakdown aligned with it.\n\n"
                                            + cost_breakdown_text
                                        )
                                    })

                            llm_messages.extend(conversation_history)
                            
                            async with httpx.AsyncClient(timeout=60.0) as client:
                                print(
                                    f"OpenRouter request -> model={OPENROUTER_MODEL}, "
                                    f"messages={len(llm_messages)}, max_tokens={OPENROUTER_MAX_TOKENS}, stream=False"
                                )
                                response = await client.post(
                                    OPENROUTER_API_URL,
                                    headers={
                                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                                        "Content-Type": "application/json",
                                        "HTTP-Referer": "http://localhost:3000",
                                        "X-Title": "DevOps AI Agent"
                                    },
                                    json={
                                        "model": OPENROUTER_MODEL,
                                        "messages": llm_messages,
                                        "max_tokens": OPENROUTER_MAX_TOKENS,
                                        "stream": False
                                    }
                                )
                                
                                if response.status_code == 200:
                                    result = response.json()
                                    ai_message = result["choices"][0]["message"]["content"]
                                else:
                                    error_msg = f"OpenRouter API error: {response.status_code}"
                                    print(f"OpenRouter error: {response.status_code} - {response.text}")
                                    await websocket.send_json({
                                        "type": "error",
                                        "content": error_msg,
                                        "timestamp": datetime.utcnow().isoformat()
                                    })
                                    continue

                        if is_deployment_context:
                            _stored_ctx = chat_sessions.get(session_id, {}).get("deploymentContext") if session_id else None
                            _code_analysis = (_stored_ctx or {}).get("codeAnalysis") if _stored_ctx else None
                            ai_message = _normalize_deployment_reply(
                                ai_message,
                                _code_analysis,
                                cost_breakdown_text,
                            )

                        # Fallback to echo if no API key configured
                        if ai_message is None:
                            ai_message = f"Echo: {user_content}"
                        
                        # Classify message intent
                        message_intent = classify_message_intent(ai_message)
                        print(f"🏷️  Message intent classified as: {message_intent}")
                        print(f"   Content preview: {ai_message[:100]}...")
                        
                        # Add AI response to history
                        conversation_history.append({
                            "role": "assistant",
                            "content": ai_message
                        })
                        
                        # Store in session and persist to Firestore
                        if session_id and session_id in chat_sessions:
                            ai_msg = {
                                "messageId": str(uuid.uuid4()),
                                "sessionId": session_id,
                                "senderType": "ai",
                                "senderId": "assistant",
                                "content": ai_message,
                                "role": "assistant",
                                "createdAt": datetime.utcnow().isoformat(),
                                "metadata": {
                                    "modelUsed": OPENROUTER_MODEL,
                                    "agent": active_agent_id,
                                    "intent": message_intent
                                }
                            }
                            chat_messages[session_id].append(ai_msg)
                            chat_sessions[session_id]["lastMessageAt"] = datetime.utcnow().isoformat()
                            # Persist to Firestore
                            _persist_message(session_id, ai_msg)
                            _persist_session(chat_sessions[session_id])
                        
                        # Send response to client
                        response_data = {
                            "type": "response",
                            "content": ai_message,
                            "timestamp": datetime.utcnow().isoformat(),
                            "session_id": session_id,
                            "model": OPENROUTER_MODEL,
                            "agent": active_agent_id,
                            "intent": message_intent
                        }
                        print(f"📤 Sending WebSocket response with intent: {message_intent}")
                        await websocket.send_json(response_data)
                                
                    except httpx.TimeoutException:
                        await websocket.send_json({
                            "type": "error",
                            "content": "Request timeout. Please try again.",
                            "timestamp": datetime.utcnow().isoformat()
                        })
                    except Exception as e:
                        await websocket.send_json({
                            "type": "error",
                            "content": f"Error calling AI service: {str(e)}",
                            "timestamp": datetime.utcnow().isoformat()
                        })
                
                elif message.get("type") == "clear":
                    # Clear conversation history
                    conversation_history = []
                    await websocket.send_json({
                        "type": "status",
                        "content": "Conversation cleared",
                        "timestamp": datetime.utcnow().isoformat()
                    })
                
                elif message.get("type") == "ping":
                    # Keepalive ping
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat()
                    })
                    
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "content": "Invalid JSON format",
                    "timestamp": datetime.utcnow().isoformat()
                })
                
    except WebSocketDisconnect:
        print(f"Client disconnected from chat (session: {current_session_id})")
    except Exception as e:
        print(f"Chat WebSocket error: {str(e)}")
        try:
            await websocket.close()
        except:
            pass


@chat_router.post("/chat")
async def chat_http():
    """
    HTTP endpoint for chat (non-streaming).
    Use WebSocket endpoint /ws/chat for real-time streaming.
    """
    # Use a configurable public WS base so this endpoint returns a usable URL
    # in any environment (dev, staging, production). Falls back to localhost
    # only when nothing is configured.
    ws_base = (
        os.getenv("PUBLIC_WS_URL")
        or os.getenv("NEXT_PUBLIC_WS_URL")
        or "ws://localhost:8000"
    ).rstrip("/")
    return {
        "message": "Please use WebSocket endpoint /ws/chat for real-time chat",
        "websocket_url": f"{ws_base}/api/ws/chat",
    }


