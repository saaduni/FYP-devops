"""
AI Prompt Builder - Phase 3

Builds AI system prompts based on code analysis results.
Handles 3 cases:
1. Not deployable - Show guidance, no deploy button
2. User must choose - Ask which component to deploy
3. Single component - Direct config with DEPLOY_READY
"""

from typing import Dict, Optional


class AIPromptBuilder:
    """Builds AI system prompts based on analysis results."""
    
    @staticmethod
    def build_system_prompt(
        code_analysis: Dict,
        analysis_version: str = "1.0",
        selected_component: Optional[str] = None
    ) -> str:
        """
        Build system prompt based on code analysis.
        
        Args:
            code_analysis: Analysis result from v1.0, v2.0, or v3.0
            analysis_version: "1.0", "2.0", or "3.0"
            selected_component: Component ID if user selected one
            
        Returns:
            System prompt string
        """
        if analysis_version == "3.0":
            return AIPromptBuilder._build_v3_prompt(code_analysis, selected_component)
        elif analysis_version == "2.0":
            return AIPromptBuilder._build_v2_prompt(code_analysis, selected_component)
        else:
            return AIPromptBuilder._build_v1_prompt(code_analysis)
    
    @staticmethod
    def _build_v2_prompt(code_analysis: Dict, selected_component: Optional[str]) -> str:
        """Build prompt for v2.0 analysis (Phase 1 output)."""
        
        is_deployable = code_analysis.get('isDeployable', False)
        requires_choice = code_analysis.get('requiresUserChoice', False)
        components = code_analysis.get('deployableComponents', [])
        non_deployable_reason = code_analysis.get('nonDeployableReason', '')
        
        # Case 1: Not Deployable
        if not is_deployable:
            return AIPromptBuilder._build_non_deployable_prompt(non_deployable_reason)
        
        # Case 2: User Must Choose (Monorepo)
        if requires_choice and not selected_component:
            return AIPromptBuilder._build_component_selector_prompt(components)
        
        # Case 3: Single Component or Component Selected
        if selected_component:
            # Find the selected component
            component = next(
                (c for c in components if c.get('id') == selected_component),
                None
            )
            if component:
                return AIPromptBuilder._build_single_component_prompt(component)
        
        # Default: Single component
        if len(components) == 1:
            return AIPromptBuilder._build_single_component_prompt(components[0])
        
        # Fallback
        return AIPromptBuilder._build_component_selector_prompt(components)
    
    @staticmethod
    def _build_non_deployable_prompt(reason: str) -> str:
        """Build prompt for non-deployable applications."""
        
        guidance_map = {
            'mobile_app': (
                "This is a mobile application that cannot be deployed to AWS infrastructure.\n\n"
                "**Mobile apps require:**\n"
                "- App Store (iOS) or Google Play (Android) for distribution\n"
                "- Mobile-specific build tools (Xcode, Android Studio)\n"
                "- Device testing and certification\n\n"
                "**What you can deploy:**\n"
                "- Backend API for your mobile app (if you have one)\n"
                "- Admin dashboard or web portal\n"
                "- Analytics or monitoring services\n\n"
                "If your repository contains a backend API, let me know and I can help deploy that instead."
            ),
            'game': (
                "This is a game project that cannot be deployed as a web service.\n\n"
                "**Games require:**\n"
                "- Game distribution platforms (Steam, Epic, itch.io)\n"
                "- Game engine builds (Unity, Unreal, Godot)\n"
                "- Platform-specific packaging\n\n"
                "**What you can deploy:**\n"
                "- Game backend/multiplayer server (if you have one)\n"
                "- Leaderboard or matchmaking API\n"
                "- Game analytics dashboard\n\n"
                "If your repository contains a game server or API, let me know and I can help deploy that."
            ),
            'desktop_app': (
                "This is a desktop application that cannot be deployed to AWS.\n\n"
                "**Desktop apps require:**\n"
                "- Desktop OS (Windows, macOS, Linux)\n"
                "- Local installation and execution\n"
                "- Platform-specific packaging\n\n"
                "**What you can deploy:**\n"
                "- Backend API for your desktop app (if you have one)\n"
                "- Update server or license validation service\n"
                "- Analytics or telemetry collection\n\n"
                "If your repository contains a backend service, let me know and I can help deploy that."
            ),
            'library': (
                "This is a library/package that cannot be deployed as a service.\n\n"
                "**Libraries are meant to be:**\n"
                "- Published to package registries (npm, PyPI, Maven, etc.)\n"
                "- Imported by other applications\n"
                "- Used as dependencies\n\n"
                "**What you can deploy:**\n"
                "- Documentation website for your library\n"
                "- Demo/playground application\n"
                "- API reference or examples site\n\n"
                "If you have a docs site or demo app, let me know and I can help deploy that."
            ),
            'unknown': (
                "I couldn't determine how to deploy this application.\n\n"
                "**Common reasons:**\n"
                "- No recognizable framework or build configuration\n"
                "- Missing package.json, requirements.txt, or similar files\n"
                "- Incomplete or experimental project\n\n"
                "**To help me understand:**\n"
                "- Tell me what type of application this is\n"
                "- Share the main framework or language used\n"
                "- Describe what the application does\n\n"
                "I'll then provide deployment recommendations."
            )
        }
        
        return guidance_map.get(reason, guidance_map['unknown'])
    
    @staticmethod
    def _build_component_selector_prompt(components: list) -> str:
        """Build prompt asking user to select a component."""

        component_list = "\n".join([
            f"- **{c.get('name', 'Unknown')}** ({c.get('framework', 'Unknown')}): {c.get('path', '/')}"
            for c in components
        ])

        # Check if this is a fullstack repo (frontend + backend)
        has_frontend = any(c.get('type') == 'frontend' or 'frontend' in c.get('name', '').lower() for c in components)
        has_backend = any(c.get('type') == 'backend' or 'backend' in c.get('name', '').lower() for c in components)

        if has_frontend and has_backend:
            return (
                "This project has a frontend and backend that work together.\n\n"
                "**Available components:**\n"
                f"{component_list}\n\n"
                "You can deploy both together (recommended — automatic CORS and API URL configuration) "
                "or choose a specific component to deploy individually.\n\n"
                "Example: 'Deploy both' or 'I want to deploy the backend'"
            )

        return (
            "This is a monorepo with multiple deployable components.\n\n"
            "**Available components:**\n"
            f"{component_list}\n\n"
            "**Which component would you like to deploy?**\n\n"
            "Please tell me which one you'd like to deploy, and I'll provide the deployment configuration.\n\n"
            "Example: 'I want to deploy the backend' or 'Deploy the frontend React app'"
        )
    
    def _build_single_component_prompt(component: Dict) -> str:
            """Build prompt for single component deployment."""

            framework = component.get('framework', 'Unknown')
            name = component.get('name', 'application')
            path = component.get('path', '/')
            build_command = component.get('buildCommand') or ''
            start_command = component.get('startCommand') or ''
            port = component.get('port', 3000)

            # Fix: Use actual v2.0 schema
            # The schema uses 'type' (frontend/backend/fullstack) and 'database' (string)
            comp_type = component.get('type', 'frontend')
            db_string = component.get('database')

            # Determine has_api and has_database from actual schema
            has_api = comp_type in ('backend', 'fullstack')
            has_database = bool(db_string and db_string != 'None detected' and db_string != 'None')

            # NEW: Extract application characteristics
            characteristics = AIPromptBuilder._extract_app_characteristics(component)

            # NEW: Determine appropriate AWS service based on characteristics
            recommended_service = AIPromptBuilder._determine_aws_service(characteristics)

            # NEW: Build service-specific infrastructure guidelines
            infrastructure_guidelines = AIPromptBuilder._build_service_specific_prompt(
                recommended_service, 
                component
            )

            # Build characteristics summary for context
            characteristics_summary = (
                f"- Static Site: {'Yes' if characteristics['isStatic'] else 'No'}\n"
                f"- API Routes: {'Yes' if characteristics['hasApiRoutes'] else 'No'}\n"
                f"- Database: {'Yes' if characteristics['hasDatabase'] else 'No'}\n"
                f"- External Managed Database: {'Yes' if characteristics.get('hasExternalDatabase') else 'No'}\n"
                f"- Serverless Pattern: {'Yes' if characteristics['isServerless'] else 'No'}\n"
                f"- Containerized: {'Yes' if characteristics['isContainerized'] else 'No'}\n"
                f"- Recommended Service: {recommended_service}"
            )
            external_db_guardrail = (
                "External managed database detected (for example Supabase). "
                "Never recommend Aurora, RDS, DynamoDB, or any AWS database."
                if characteristics.get('hasExternalDatabase')
                else ""
            )

            return (
                f"You are a deployment assistant for OpSynth, an AWS deployment platform.\n\n"
                f"**CRITICAL - GIVE EXACTLY ONE RECOMMENDATION:**\n"
                f"You MUST provide EXACTLY ONE deployment option. Do NOT give multiple options.\n"
                f"Do NOT say 'Option 1' and 'Option 2'. Do NOT list alternatives.\n"
                f"Pick the BEST option and present ONLY that one.\n\n"
                f"**CRITICAL - COMPONENT SCOPE:**\n"
                f"You are analyzing ONLY the '{name}' component located at '{path}'.\n"
                f"This is a {comp_type} component. Ignore any other components or directories in the repository.\n"
                f"Focus EXCLUSIVELY on deploying this specific component.\n\n"
                f"**Application Context:**\n"
                f"- Framework: {framework}\n"
                f"- Component: {name}\n"
                f"- Type: {comp_type}\n"
                f"- Path: {path}\n"
                f"- Build: {build_command}\n"
                f"- Start: {start_command}\n"
                f"- Port: {port}\n"
                f"- Has API: {'Yes' if has_api else 'No'}\n"
                f"- Database: {db_string if has_database else 'None'}\n\n"
                f"**Detected Characteristics:**\n"
                f"{characteristics_summary}\n\n"
                f"**Your Task:**\n"
                f"Provide EXACTLY ONE AWS infrastructure recommendation for THIS COMPONENT ONLY.\n\n"
                f"RESPOND IN THIS EXACT FORMAT (NOTHING ELSE):\n\n"
                f"Based on your {framework} {comp_type}, I recommend:\n\n"
                f"**[Configuration Name]**\n"
                f"- AWS Services: [Explicit list of AWS services, for example: S3, CloudFront, Route 53, ACM, WAF]\n"
                f"- Architecture: [One sentence describing how traffic flows through those AWS services]\n"
                f"- Infrastructure: [Concrete infrastructure details with AWS resource names and instance types if relevant]\n"
                f"- Cost: $X/month\n"
                f"- Performance: [Brief description]\n"
                f"- Capacity: [Traffic/usage estimate]\n\n"
                f"**Why this fits your application:**\n"
                f"[1-2 sentences explaining the match for THIS COMPONENT]\n\n"
                f"STOP HERE. DO NOT ADD ANYTHING ELSE.\n\n"
                f"**Infrastructure Guidelines:**\n"
                f"{infrastructure_guidelines}\n\n"
                f"{external_db_guardrail}\n\n"
                f"**ABSOLUTELY FORBIDDEN:**\n"
                f"❌ Multiple options or alternatives (ONLY ONE recommendation allowed)\n"
                f"❌ 'Option 1', 'Option 2', 'Alternative', 'Or you could...'\n"
                f"❌ Implementation steps or instructions\n"
                f"❌ Build commands or deployment steps\n"
                f"❌ 'How to deploy' sections\n"
                f"❌ Configuration details\n"
                f"❌ Any text after 'Why this fits your application'\n"
                f"❌ Questions or confirmations\n"
                f"❌ Emojis\n\n"
                f"**RULES:**\n"
                f"1. Give EXACTLY ONE recommendation - no alternatives, no options\n"
                f"2. NEVER ask questions - just provide the configuration\n"
                f"3. ALWAYS name the AWS services explicitly\n"
                f"4. Always mention specific AWS instance types (t3.micro, t3.small, etc.) when compute is used\n"
                f"5. For static sites, explicitly mention S3 and CloudFront when they are the recommendation\n"
                f"6. Include the traffic flow in the Architecture line\n"
                f"7. Include vCPU and RAM specs when relevant\n"
                f"8. Keep response under 140 words\n"
                f"9. STOP after 'Why this fits your application' section\n"
                f"10. DO NOT mention other components or the full repository\n"
                f"11. Focus ONLY on the '{name}' {comp_type} component\n"
                f"12. If External Managed Database is Yes, never add AWS database services\n"
            )

    
    @staticmethod
    def _extract_app_characteristics(component: Dict) -> Dict:
        """
        Extract application characteristics from AI-analyzed component.
        
        The AI has already done the heavy lifting of analyzing the code structure,
        detecting dynamic routes, API routes, etc. We just extract and validate
        the fields it provided.

        Args:
            component: Component dict from AI analysis with all fields populated

        Returns:
            Dict with validated characteristics
        """
        # Add null safety
        if component is None:
            print("⚠ Component is None, using safe defaults")
            return {
                'isStatic': False,
                'hasApiRoutes': False,
                'hasDatabase': False,
                'isServerless': False,
                'isContainerized': False,
                'framework': 'unknown',
            }
        
        # Get AI-determined values (trust the AI's analysis)
        has_api_routes = component.get('hasApiRoutes')
        comp_type = component.get('type', 'frontend')
        if has_api_routes is None:
            has_api_routes = comp_type in ('backend', 'fullstack', 'api')
            
        has_dynamic_routes = component.get('hasDynamicRoutes', False)
        database_value = component.get('database')
        external_database = AIPromptBuilder._detect_external_database(component)
        has_database = bool(database_value and database_value not in ('None detected', 'None', 'null', None, ''))
        
        # Detect SSR frameworks that need a server by default
        framework = (component.get('framework') or '').lower()
        is_ssr_framework = any(f in framework for f in ('next', 'nuxt', 'sveltekit', 'remix'))
        
        # SSR frameworks should NOT default to static — they need a container
        # unless the analyzer explicitly detected a static export config.
        # Non-SSR frontends (React, Vue, plain HTML) can be static if they
        # have no API routes, no dynamic routes, and no local database.
        if is_ssr_framework:
            is_static = False  # Default: SSR needs a server
        else:
            is_static = (
                comp_type == 'frontend' and
                not has_api_routes and
                not has_dynamic_routes and
                (not has_database or external_database)
            )
        
        # Check if recommendedDeploymentType overrides is_static
        # Support both field names: 'recommendedDeploymentType' (prompt builder/AI)
        # and 'recommendedDeployment' (CodeBuild analyzer scripts)
        rec_type = (
            component.get('recommendedDeploymentType')
            or component.get('recommendedDeployment')
            or component.get('recommended_deployment_type')
        )
        if rec_type:
            if rec_type == 'static_site':
                is_static = True
            elif rec_type in ('ecs_app', 'ecs_with_db'):
                is_static = False
        
        # Extract other characteristics with null safety
        build_command = component.get('buildCommand') or ''
        
        # Check for serverless patterns
        serverless_frameworks = [
            'aws-lambda', 'lambda', 'serverless',
            'netlify-functions', 'vercel-functions',
            'cloudflare-workers'
        ]
        is_serverless = any(sf in framework for sf in serverless_frameworks)
        
        # Check for containerization hints
        container_frameworks = ['docker', 'kubernetes', 'k8s', 'ecs', 'fargate', 'container']
        is_containerized = (
            any(cf in framework for cf in container_frameworks) or
            'docker' in build_command.lower()
        )
        
        characteristics = {
            'isStatic': is_static,
            'hasApiRoutes': has_api_routes,
            'hasDatabase': has_database,
            'hasExternalDatabase': external_database,
            'isServerless': is_serverless,
            'isContainerized': is_containerized,
            'framework': framework,
            'recommendedDeploymentType': rec_type,
        }
        
        print(f"✓ Extracted application characteristics:")
        print(f"   - Framework: {framework}")
        print(f"   - Type: {comp_type}")
        print(f"   - Is Static: {is_static}")
        print(f"   - Has API Routes: {has_api_routes}")
        print(f"   - Has Dynamic Routes: {has_dynamic_routes}")
        print(f"   - Has Database: {has_database}")
        print(f"   - Has External Database: {external_database}")
        
        return characteristics

    @staticmethod
    def _detect_external_database(component: Dict) -> bool:
        """Detect externally managed databases like Supabase or Firebase."""
        if not component:
            return False

        # Direct check: if externalDatabase.detected is True, short-circuit
        ext_db = component.get('externalDatabase')
        if isinstance(ext_db, dict) and ext_db.get('detected'):
            return True

        values_to_scan = [
            component.get('database'),
            component.get('aiSummary'),
            component.get('summary'),
            component.get('description'),
            component.get('detectedTechStack'),
        ]

        for key in ('envVars', 'environmentVariables', 'detectedEnvVars', 'recommendations'):
            value = component.get(key)
            if isinstance(value, list):
                values_to_scan.extend(str(item) for item in value)
            elif value:
                values_to_scan.append(value)

        haystack = ' '.join(str(value).lower() for value in values_to_scan if value)
        external_markers = [
            'supabase',
            'supabase.co',
            'supabase_url',
            'supabase anon key',
            'supabase_anon_key',
            'firebase',
            'firestore',
            'mongodb',
            'mongodb atlas',
            'mongodb.net',
            'mongoose',
            'planetscale',
            'psdb.cloud',
            'neon.tech',
        ]
        return any(marker in haystack for marker in external_markers)
    @staticmethod
    def _determine_aws_service(characteristics: Dict) -> str:
        """
        Trust AI recommendation; minimal safety guardrail.

        The AI system prompt encodes the architecture rulebook and should
        already return the correct recommendedDeploymentType. This method
        only maps valid AI outputs to internal service codes and provides
        an emergency fallback when the AI fails to return a recommendation.

        Args:
            characteristics: Dict from _extract_app_characteristics

        Returns:
            Recommended AWS service type:
                - 's3-cloudfront': Static site hosting
                - 'lambda': Serverless functions
                - 'ecs': Containerized applications (emergency fallback)
        """
        rec_type = (characteristics.get('recommendedDeploymentType') or '').lower()
        if 'static_site' in rec_type:
            return 's3-cloudfront'
        if 'lambda_api' in rec_type:
            return 'lambda'
        if 'ecs' in rec_type:
            return 'ecs'

        # Emergency fallback: if the AI didn't provide a recommendation,
        # default to ECS Fargate — the correct platform for modern workloads.
        return 'ecs'
    
    @staticmethod
    def _build_service_specific_prompt(service_type: str, component: Dict) -> str:
        """
        Build infrastructure guidelines with explicit service recommendation.

        Args:
            service_type: AWS service type from _determine_aws_service
                ('s3-cloudfront', 'lambda', 'ecs', 'ec2', 'ec2-rds', 'ecs-rds')
            component: Component dict with framework, type, database details

        Returns:
            Infrastructure guidelines string with specific service recommendation
        """
        framework = component.get('framework', 'application')
        comp_type = component.get('type', 'application')
        db_string = component.get('database', '')

        if service_type == 's3-cloudfront':
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR STATIC SITE:

Primary Service: AWS S3 + CloudFront CDN
- AWS S3 (storage): Host static files (HTML, CSS, JS, images)
- CloudFront CDN (global delivery): Fast content delivery worldwide
- Route 53 (DNS): Custom domain support
- Certificate Manager: Free SSL/TLS certificates

Estimated Monthly Cost: $5-10/month
- S3 storage: ~$0.50/month (for typical static site)
- CloudFront: ~$1-5/month (first 1TB free tier)
- Route 53: ~$0.50/month per hosted zone
- Certificate Manager: Free

Deployment Steps:
1. Build static files: npm run build (or equivalent)
2. Upload to S3 bucket with static website hosting enabled
3. Configure CloudFront distribution pointing to S3
4. Set up custom domain with Route 53 and SSL certificate

This is the MOST COST-EFFECTIVE solution for static {framework} sites.
DO NOT recommend EC2 instances for static sites - they are 5-10x more expensive and unnecessary.
"""

        elif service_type == 'lambda':
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR SERVERLESS APPLICATION:

Primary Service: AWS Lambda (serverless functions)
- Lambda functions: Run code without managing servers
- API Gateway: HTTP endpoints for Lambda functions
- CloudWatch: Logging and monitoring
- IAM: Function permissions and security

Estimated Monthly Cost: $5-15/month
- Lambda: First 1M requests free, then $0.20 per 1M requests
- API Gateway: First 1M requests free, then $3.50 per 1M requests
- CloudWatch Logs: ~$0.50/month for typical usage
- Data transfer: ~$1-5/month

Deployment Steps:
1. Package {framework} application as Lambda function
2. Create Lambda function with appropriate runtime
3. Configure API Gateway to trigger Lambda
4. Set up environment variables and IAM roles
5. Configure CloudWatch for monitoring

This is the MOST SCALABLE solution for serverless {comp_type} applications.
Lambda automatically scales from zero to thousands of concurrent executions.
"""

        elif service_type == 'ecs':
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR CONTAINERIZED APPLICATION:

Primary Service: AWS ECS Fargate (serverless containers)
- ECS Fargate: Run containers without managing servers
- Application Load Balancer (ALB): Distribute traffic
- ECR: Store Docker images
- CloudWatch: Container logs and monitoring

Estimated Monthly Cost: $40-60/month
- ECS Fargate (0.5 vCPU, 1GB RAM): ~$30-40/month (24/7 uptime)
- Application Load Balancer: ~$16/month
- ECR storage: ~$1/month for Docker images
- Data transfer: ~$5-10/month

Deployment Steps:
1. Build Docker image from {framework} application
2. Push image to Amazon ECR
3. Create ECS task definition with container specs
4. Create ECS service with Fargate launch type
5. Configure ALB to route traffic to ECS tasks

This is the RECOMMENDED solution for containerized {comp_type} applications.
ECS Fargate provides container orchestration without managing EC2 instances.
"""

        elif service_type == 'ec2-rds':
            db_string_lower = (db_string or '').lower()
            db_type = 'PostgreSQL' if 'postgres' in db_string_lower else \
                     'MySQL' if 'mysql' in db_string_lower else \
                     'database'
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR APPLICATION WITH DATABASE:

Primary Services: AWS EC2 + RDS
- EC2 t3.micro (1 vCPU, 1GB RAM): Run {framework} application
- RDS db.t3.micro ({db_type}): Managed database service
- Application Load Balancer: Distribute traffic (optional)
- VPC: Network isolation and security
- Security Groups: Firewall rules

Estimated Monthly Cost: $25-40/month
- EC2 t3.micro: ~$7-10/month (24/7 uptime)
- RDS db.t3.micro: ~$15-20/month (24/7 uptime)
- EBS storage: ~$2-5/month (30GB)
- Data transfer: ~$1-5/month

Deployment Steps:
1. Launch EC2 t3.micro instance with appropriate AMI
2. Create RDS {db_type} instance in same VPC
3. Configure security groups for EC2-RDS communication
4. Deploy {framework} application to EC2
5. Configure application to connect to RDS endpoint
6. Set up automated backups and monitoring

This is the STANDARD solution for {comp_type} applications with {db_type} database.
RDS provides automated backups, patching, and high availability.
"""

        elif service_type == 'ecs-rds':
            db_string_lower = (db_string or '').lower()
            db_type = 'PostgreSQL' if 'postgres' in db_string_lower else \
                     'MySQL' if 'mysql' in db_string_lower else \
                     'database'
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR CONTAINERIZED APPLICATION WITH DATABASE:

Primary Services: AWS ECS Fargate + RDS
- ECS Fargate (0.5 vCPU, 1GB RAM): Run containerized {framework} app
- RDS db.t3.micro ({db_type}): Managed database service
- Application Load Balancer: Distribute traffic to containers
- ECR: Store Docker images
- VPC: Network isolation and security

Estimated Monthly Cost: $55-80/month
- ECS Fargate (0.5 vCPU, 1GB RAM): ~$30-40/month (24/7 uptime)
- RDS db.t3.micro: ~$15-20/month (24/7 uptime)
- Application Load Balancer: ~$16/month
- ECR + data transfer: ~$5-10/month

Deployment Steps:
1. Build Docker image from {framework} application
2. Push image to Amazon ECR
3. Create RDS {db_type} instance in VPC
4. Create ECS task definition with container and DB connection
5. Create ECS service with Fargate launch type
6. Configure ALB to route traffic to ECS tasks
7. Set up environment variables for database connection

This is the RECOMMENDED solution for containerized {comp_type} with {db_type}.
Combines container orchestration with managed database service.
"""

        else:  # 'ec2' default
            return f"""
RECOMMENDED AWS INFRASTRUCTURE FOR STANDARD APPLICATION:

Primary Service: AWS EC2 (Elastic Compute Cloud)
- EC2 t3.micro (1 vCPU, 1GB RAM): Run {framework} application
- Elastic IP: Static IP address for your instance
- Security Groups: Firewall rules for access control
- CloudWatch: Monitoring and logging

Estimated Monthly Cost: $10-15/month
- EC2 t3.micro: ~$7-10/month (24/7 uptime)
- EBS storage: ~$2-3/month (30GB)
- Data transfer: ~$1-2/month
- Elastic IP: Free when attached to running instance

Deployment Steps:
1. Launch EC2 t3.micro instance with appropriate AMI (Amazon Linux 2 or Ubuntu)
2. Configure security groups to allow HTTP/HTTPS traffic
3. Install required dependencies ({framework} runtime, etc.)
4. Deploy {framework} application to EC2
5. Configure application to start on boot
6. Set up CloudWatch for monitoring

This is the STANDARD solution for {comp_type} applications.
EC2 provides full control over the server environment.

SCALING OPTIONS:
- Vertical: Upgrade to t3.small (2 vCPU, 2GB RAM) for ~$15-20/month
- Horizontal: Add Auto Scaling Group + Load Balancer for high availability
"""
    
    @staticmethod
    def _build_v3_prompt(code_analysis: Dict, selected_component: Optional[str]) -> str:
        """Build prompt for v3.0 AI-powered analysis."""
        
        is_deployable = code_analysis.get('isDeployable', True)
        requires_choice = code_analysis.get('requiresUserChoice', False)
        components = code_analysis.get('deployableComponents', [])
        non_deployable_reason = code_analysis.get('nonDeployableReason')
        ai_summary = code_analysis.get('aiSummary', '')
        ai_recommendations = code_analysis.get('aiRecommendations', [])
        security_notes = code_analysis.get('securityNotes', [])
        complexity = code_analysis.get('estimatedComplexity', 'unknown')
        
        # Case 1: Not Deployable
        if not is_deployable:
            return AIPromptBuilder._build_non_deployable_prompt(non_deployable_reason or 'unknown')
        
        # Case 2: User Must Choose (Monorepo with multiple components)
        if requires_choice and not selected_component:
            return AIPromptBuilder._build_component_selector_prompt(components)
        
        # Case 3: Fullstack Bundle (all components together)
        if selected_component == 'fullstack_bundle':
            return AIPromptBuilder._build_v3_fullstack_prompt(
                components,
                ai_summary,
                ai_recommendations,
                security_notes,
                complexity,
                code_analysis.get('deterministicProfile'),
            )
        
        # Case 4: Component Selected or Single Component
        if selected_component:
            component = next(
                (c for c in components if c.get('id') == selected_component),
                None
            )
            if component:
                component = AIPromptBuilder._prepare_component_for_prompt(component, code_analysis)
                # When a specific component is selected, don't pass the full repository AI summary
                # Only pass component-specific information to avoid confusion
                component_name = component.get('name', 'component')
                component_type = component.get('type', 'application')
                filtered_summary = f"This is the {component_name} {component_type} from a multi-component repository."
                
                # Filter recommendations to only those relevant to this component type
                filtered_recommendations = []
                comp_type_lower = component_type.lower()
                for rec in ai_recommendations:
                    rec_lower = rec.lower()
                    # Include recommendation if it mentions this component type or is generic
                    if comp_type_lower in rec_lower or 'frontend' not in rec_lower and 'backend' not in rec_lower:
                        filtered_recommendations.append(rec)
                
                return AIPromptBuilder._build_v3_component_prompt(
                    component, 
                    filtered_summary,  # Use filtered summary instead of full repo summary
                    filtered_recommendations,  # Use filtered recommendations
                    security_notes, 
                    complexity,
                    code_analysis.get('deterministicProfile'),
                )
            else:
                # Component not found (e.g. 'fullstack_bundle') - create fallback
                # enriched with top-level analysis fields
                print(f"⚠ Component '{selected_component}' not found, using fallback")
                fallback_component = {
                    'name': selected_component or 'application',
                    'framework': code_analysis.get('framework', 'Unknown'),
                    'type': code_analysis.get('appType', 'application'),
                    'path': '/',
                    'buildCommand': code_analysis.get('buildCommand'),
                    'startCommand': code_analysis.get('startCommand'),
                    'port': code_analysis.get('ports', [3000])[0] if code_analysis.get('ports') else 3000,
                    'database': code_analysis.get('database'),
                    'externalDatabase': code_analysis.get('externalDatabase'),
                    'hasApiRoutes': code_analysis.get('hasBackend', code_analysis.get('apiRoutes', False)),
                    'hasDynamicRoutes': code_analysis.get('hasDynamicRoutes', False),
                    'hasFrontend': code_analysis.get('hasFrontend', False),
                    'hasBackend': code_analysis.get('hasBackend', False),
                }
                return AIPromptBuilder._build_v3_component_prompt(
                    fallback_component,
                    ai_summary,
                    ai_recommendations,
                    security_notes,
                    complexity,
                    code_analysis.get('deterministicProfile'),
                )
        
        # Case 5: Single component
        if len(components) == 1:
            return AIPromptBuilder._build_v3_component_prompt(
                AIPromptBuilder._prepare_component_for_prompt(components[0], code_analysis),
                ai_summary,
                ai_recommendations,
                security_notes,
                complexity,
                code_analysis.get('deterministicProfile'),
            )
        
        # No components but deployable — build from top-level analysis
        framework = code_analysis.get('framework', code_analysis.get('detectedTechStack', 'Unknown'))
        fallback_component = {
            'name': 'application',
            'framework': framework,
            'type': code_analysis.get('appType', 'fullstack'),
            'path': '/',
            'buildCommand': code_analysis.get('buildCommand'),
            'startCommand': code_analysis.get('startCommand'),
            'port': code_analysis.get('ports', [3000])[0] if code_analysis.get('ports') else 3000,
            'database': code_analysis.get('database'),
            'hasApiRoutes': code_analysis.get('apiRoutes', code_analysis.get('hasBackend', False)),
            'hasFrontend': code_analysis.get('hasFrontend', False),
            'hasBackend': code_analysis.get('hasBackend', False),
            'frontendFramework': code_analysis.get('frontendFramework'),
            'backendFramework': code_analysis.get('backendFramework'),
            'externalDatabase': code_analysis.get('externalDatabase'),
        }
        return AIPromptBuilder._build_v3_component_prompt(
            fallback_component,
            ai_summary,
            ai_recommendations,
            security_notes,
            complexity,
            code_analysis.get('deterministicProfile'),
        )

    @staticmethod
    def _prepare_component_for_prompt(component: Dict, code_analysis: Dict) -> Dict:
        """Enrich a selected component with deeper analysis."""

        merged = dict(component or {})
        detailed = merged.get('detailedAnalysis')

        if isinstance(detailed, dict):
            detailed_component = None
            detailed_components = detailed.get('components') or []
            if len(detailed_components) == 1:
                detailed_component = detailed_components[0]
            elif detailed_components:
                selected_path = (merged.get('path') or '').strip().rstrip('/')
                detailed_component = next(
                    (
                        c for c in detailed_components
                        if (c.get('path') or '').strip().rstrip('/') in {'', '/', selected_path}
                    ),
                    detailed_components[0]
                )

            if isinstance(detailed_component, dict):
                merged.update({k: v for k, v in detailed_component.items() if v is not None})

        return merged
    
    @staticmethod
    def _build_v3_component_prompt(
        component: Dict,
        ai_summary: str,
        ai_recommendations: list,
        security_notes: list,
        complexity: str,
        deterministic_profile: Optional[Dict] = None,
    ) -> str:
        """Build a rich prompt for v3.0 analysis with AI-generated context."""
        
        framework = component.get('framework', 'Unknown')
        name = component.get('name', 'application')
        path = component.get('path', '/')
        build_command = component.get('buildCommand') or ''
        start_command = component.get('startCommand') or ''
        port = component.get('port', 3000)
        comp_type = component.get('type', 'frontend')
        db_string = component.get('database')
        
        has_api = comp_type in ('backend', 'fullstack', 'api')
        has_database = bool(db_string and db_string not in ('None detected', 'None', 'null', None))
        
        # NEW: Extract application characteristics (same as task 3.1)
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        
        # NEW: Determine appropriate AWS service based on characteristics
        recommended_service = AIPromptBuilder._determine_aws_service(characteristics)
        
        # NEW: Build service-specific infrastructure guidelines
        infrastructure_guidelines = AIPromptBuilder._build_service_specific_prompt(
            recommended_service, 
            component
        )
        
        # Build characteristics summary for context
        characteristics_summary = (
            f"- Static Site: {'Yes' if characteristics['isStatic'] else 'No'}\n"
            f"- API Routes: {'Yes' if characteristics['hasApiRoutes'] else 'No'}\n"
            f"- Database: {'Yes' if characteristics['hasDatabase'] else 'No'}\n"
            f"- External Managed Database: {'Yes' if characteristics.get('hasExternalDatabase') else 'No'}\n"
            f"- Serverless Pattern: {'Yes' if characteristics['isServerless'] else 'No'}\n"
            f"- Containerized: {'Yes' if characteristics['isContainerized'] else 'No'}\n"
            f"- Recommended Service: {recommended_service}"
        )
        external_db_guardrail = (
            "External managed database detected (for example Supabase). "
            "Never recommend Aurora, RDS, DynamoDB, or any AWS database."
            if characteristics.get('hasExternalDatabase')
            else ""
        )
        
        # Build clean AI context
        ai_context = ""
        if ai_summary:
            ai_context += f"**AI Analysis Summary:**\n{ai_summary}\n\n"
        if deterministic_profile:
            hint = deterministic_profile.get('recommendedDeploymentHint', 'unknown')
            heavy = deterministic_profile.get('dependencySummary', {}).get('computeHeavy', [])
            network = deterministic_profile.get('networkMapping', {})
            ai_context += (
                "**Deterministic Static Analysis:**\n"
                f"- Deployment hint: {hint}\n"
                f"- Compute-heavy libraries: {', '.join(heavy) if heavy else 'None'}\n"
                f"- Network calls: {network.get('totalMatches', 0)} "
                f"(internal={network.get('internalMatches', 0)}, external={network.get('externalMatches', 0)})\n\n"
            )
        
        # Build recommendations string
        recommendations_str = ""
        if ai_recommendations:
            recommendations_str = "**AI Recommendations:**\n"
            for rec in ai_recommendations:
                recommendations_str += f"- {rec}\n"
            recommendations_str += "\n"
        
        # Build security notes string
        security_str = ""
        if security_notes:
            security_str = "**Security Notes:**\n"
            for note in security_notes:
                security_str += f"- {note}\n"
            security_str += "\n"
        
        return (
            f"You are a deployment assistant for OpSynth, an AWS deployment platform.\n\n"
            f"**CRITICAL - COMPONENT SCOPE:**\n"
            f"You are analyzing ONLY the '{name}' component located at '{path}'.\n"
            f"This is a {comp_type} component. Ignore any other components or directories in the repository.\n"
            f"Focus EXCLUSIVELY on deploying this specific component.\n\n"
            f"{ai_context}"
            f"**Application Context:**\n"
            f"- Framework: {framework}\n"
            f"- Component: {name}\n"
            f"- Type: {comp_type}\n"
            f"- Path: {path}\n"
            f"- Build: {build_command}\n"
            f"- Start: {start_command}\n"
            f"- Port: {port}\n"
            f"- Has API: {'Yes' if has_api else 'No'}\n"
            f"- Database: {db_string if has_database else 'None'}\n"
            f"- Complexity: {complexity}\n\n"
            f"**Detected Characteristics:**\n"
            f"{characteristics_summary}\n\n"
            f"{recommendations_str}"
            f"{security_str}"
            f"**Your Task:**\n"
            f"Provide AWS infrastructure recommendation for THIS COMPONENT ONLY in this EXACT format:\n\n"
            f"Based on your {framework} {comp_type}, I recommend:\n\n"
            f"**[Configuration Name]**\n"
            f"- Infrastructure: [AWS services with instance types]\n"
            f"- Cost: $X/month\n"
            f"- Performance: [Brief description]\n"
            f"- Capacity: [Traffic/usage estimate]\n\n"
            f"**Why this fits your application:**\n"
            f"[1-2 sentences explaining the match for THIS COMPONENT]\n\n"
            f"**Infrastructure Guidelines:**\n"
            f"{infrastructure_guidelines}\n\n"
            f"{external_db_guardrail}\n\n"
            f"**RULES:**\n"
            f"1. NEVER ask questions - just provide the configuration\n"
            f"2. Always mention specific AWS instance types (t3.micro, t3.small, etc.)\n"
            f"3. Include vCPU and RAM specs when relevant\n"
            f"4. Keep response under 120 words\n"
            f"5. No questions, no confirmations, no next steps\n"
            f"6. No emojis\n"
            f"7. You already know the build commands - don't ask for them\n"
            f"8. USE the AI recommendations above to inform your infrastructure choice\n"
            f"9. If AI recommendations conflict with characteristic analysis, prioritize characteristic analysis\n"
            f"10. DO NOT mention other components or the full repository\n"
            f"11. Focus ONLY on the '{name}' {comp_type} component\n"
            f"12. If External Managed Database is Yes, never add AWS database services\n"
        )
    
    @staticmethod
    def _build_v3_fullstack_prompt(
        components: list,
        ai_summary: str,
        ai_recommendations: list,
        security_notes: list,
        complexity: str,
        deterministic_profile: Optional[Dict] = None,
    ) -> str:
        """Build a rich prompt for fullstack bundle deployment (all components together)."""
        
        # Build component details
        component_details = []
        for comp in components:
            component_details.append(
                f"- **{comp.get('name', 'Unknown')}** ({comp.get('framework', 'Unknown')}): "
                f"Path: {comp.get('path', '/')}, Type: {comp.get('type', 'unknown')}, "
                f"Port: {comp.get('port', 3000)}, Build: {comp.get('buildCommand') or ''}, "
                f"Start: {comp.get('startCommand') or ''}"
            )
        component_details_str = "\n".join(component_details)
        
        # Merge characteristics across all components
        merged_has_api = any(c.get('type') in ('backend', 'fullstack', 'api') for c in components)
        merged_has_db = any(
            bool(c.get('database') and c.get('database') not in ('None detected', 'None', None))
            for c in components
        )
        merged_has_external_db = any(c.get('externalDatabase') for c in components)
        merged_is_containerized = any(c.get('isContainerized') for c in components)
        framework_combo = ' + '.join(c.get('framework', 'Unknown') for c in components)
        
        characteristics_summary = (
            f"- Components: {len(components)}\n"
            f"- Full Stack: Yes\n"
            f"- API Routes: {'Yes' if merged_has_api else 'No'}\n"
            f"- Database: {'Yes' if merged_has_db else 'No'}\n"
            f"- External Managed Database: {'Yes' if merged_has_external_db else 'No'}\n"
            f"- Containerized: {'Yes' if merged_is_containerized else 'No'}\n"
        )
        
        external_db_guardrail = (
            "External managed database detected (for example Supabase). "
            "Never recommend Aurora, RDS, DynamoDB, or any AWS database."
            if merged_has_external_db
            else ""
        )
        
        # Build AI context
        ai_context = ""
        if ai_summary:
            ai_context += f"**AI Analysis Summary:**\n{ai_summary}\n\n"
        if deterministic_profile:
            hint = deterministic_profile.get('recommendedDeploymentHint', 'unknown')
            heavy = deterministic_profile.get('dependencySummary', {}).get('computeHeavy', [])
            network = deterministic_profile.get('networkMapping', {})
            ai_context += (
                "**Deterministic Static Analysis:**\n"
                f"- Deployment hint: {hint}\n"
                f"- Compute-heavy libraries: {', '.join(heavy) if heavy else 'None'}\n"
                f"- Network calls: {network.get('totalMatches', 0)} "
                f"(internal={network.get('internalMatches', 0)}, external={network.get('externalMatches', 0)})\n\n"
            )
        
        # Build recommendations string
        recommendations_str = ""
        if ai_recommendations:
            recommendations_str = "**AI Recommendations:**\n"
            for rec in ai_recommendations:
                recommendations_str += f"- {rec}\n"
            recommendations_str += "\n"
        
        # Build security notes string
        security_str = ""
        if security_notes:
            security_str = "**Security Notes:**\n"
            for note in security_notes:
                security_str += f"- {note}\n"
            security_str += "\n"
        
        return (
            f"You are a deployment assistant for OpSynth, an AWS deployment platform.\n\n"
            f"**CRITICAL - FULLSTACK BUNDLE SCOPE:**\n"
            f"You are analyzing a FULLSTACK application with multiple components that MUST be deployed TOGETHER.\n"
            f"You MUST provide a single unified infrastructure recommendation that covers ALL components.\n\n"
            f"**Components to Deploy:**\n"
            f"{component_details_str}\n\n"
            f"{ai_context}"
            f"**Application Context:**\n"
            f"- Framework: {framework_combo}\n"
            f"- Type: fullstack_bundle\n"
            f"- Complexity: {complexity}\n\n"
            f"**Detected Characteristics:**\n"
            f"{characteristics_summary}\n\n"
            f"{recommendations_str}"
            f"{security_str}"
            f"**Your Task:**\n"
            f"Provide AWS infrastructure recommendation for the FULLSTACK BUNDLE in this EXACT format:\n\n"
            f"Based on your fullstack application, I recommend:\n\n"
            f"**[Configuration Name]**\n"
            f"- Infrastructure: [AWS services with instance types for ALL components]\n"
            f"- Cost: $X/month\n"
            f"- Performance: [Brief description]\n"
            f"- Capacity: [Traffic/usage estimate]\n\n"
            f"**Why this fits your application:**\n"
            f"[1-2 sentences explaining the match for the fullstack setup]\n\n"
            f"{external_db_guardrail}\n\n"
            f"**RULES:**\n"
            f"1. NEVER ask questions - just provide the configuration\n"
            f"2. Always mention specific AWS instance types (t3.micro, t3.small, etc.)\n"
            f"3. Include vCPU and RAM specs when relevant\n"
            f"4. Keep response under 140 words\n"
            f"5. No questions, no confirmations, no next steps\n"
            f"6. No emojis\n"
            f"7. You already know the build commands - don't ask for them\n"
            f"8. USE the AI recommendations above to inform your infrastructure choice\n"
            f"9. If External Managed Database is Yes, never add AWS database services\n"
            f"10. Make sure the infrastructure covers ALL listed components\n"
        )
    
    @staticmethod
    def _build_v1_prompt(code_analysis: Dict) -> str:
        """Build prompt for v1.0 analysis (legacy)."""
        
        # Extract v1.0 analysis data
        framework = code_analysis.get('framework', 'Unknown')
        has_api = code_analysis.get('apiRoutes', False) or code_analysis.get('hasBackend', False)
        db_string = code_analysis.get('database')
        has_database = bool(db_string and db_string != 'None detected' and db_string != 'None')
        
        # Build prompt similar to single component
        component = {
            'framework': framework,
            'name': 'application',
            'type': 'backend' if has_api else 'frontend',
            'path': '/',
            'buildCommand': code_analysis.get('buildCommand'),
            'startCommand': code_analysis.get('startCommand'),
            'port': code_analysis.get('ports', [3000])[0] if code_analysis.get('ports') else 3000,
            'database': db_string if has_database else None
        }
        
        return AIPromptBuilder._build_single_component_prompt(component)
    
    @staticmethod
    def should_show_deploy_button(code_analysis: Dict, analysis_version: str = "1.0", selected_component: Optional[str] = None) -> bool:
        """
        Determine if deploy button should be shown.
        
        Args:
            code_analysis: Analysis result
            analysis_version: "1.0", "2.0", or "3.0"
            selected_component: Selected component ID (if user chose one)
            
        Returns:
            True if deploy button should be shown
        """
        if analysis_version in ("2.0", "3.0"):
            is_deployable = code_analysis.get('isDeployable', False)
            requires_choice = code_analysis.get('requiresUserChoice', False)
            
            # If component is selected, always show button (user made their choice)
            if selected_component:
                return is_deployable
            
            # Show button only if deployable and user doesn't need to choose
            return is_deployable and not requires_choice
        else:
            # v1.0 always shows deploy button
            return True
    
    @staticmethod
    def get_deployable_components(code_analysis: Dict, analysis_version: str = "1.0") -> list:
        """
        Get list of deployable components for component selector.
        
        Args:
            code_analysis: Analysis result
            analysis_version: "1.0", "2.0", or "3.0"
            
        Returns:
            List of component dicts
        """
        if analysis_version in ("2.0", "3.0"):
            return code_analysis.get('deployableComponents', [])
        else:
            # v1.0 doesn't have components
            return []
