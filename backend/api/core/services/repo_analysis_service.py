"""
Repository Analysis Service - Phase 2

Runs deep repository analysis in AWS CodeBuild to avoid GitHub API rate limits.
Uploads analysis script to S3, triggers CodeBuild, stores results.
"""

import boto3
import json
import os
import time
from typing import Dict, Optional
from datetime import datetime
from botocore.exceptions import ClientError


class RepoAnalysisService:
    """Service for running repository analysis in CodeBuild."""
    
    def __init__(self, region: str = None, aws_session: Dict = None):
        """
        Initialize the service.
        
        Args:
            region: AWS region (defaults to env var or us-east-1)
            aws_session: User's AWS session (from assume role) with s3/codebuild clients
        """
        self.region = region or os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
        
        # Use provided session or create default clients
        if aws_session:
            # Check if aws_session is a dict with clients or a boto3 Session object
            if isinstance(aws_session, dict):
                self.s3_client = aws_session.get('s3')
                self.codebuild_client = aws_session.get('codebuild')
            else:
                # It's a boto3 Session object, create clients from it
                self.s3_client = aws_session.client('s3', region_name=self.region)
                self.codebuild_client = aws_session.client('codebuild', region_name=self.region)
        else:
            # Fallback to default credentials (for setup/admin operations)
            self.s3_client = boto3.client('s3', region_name=self.region)
            self.codebuild_client = boto3.client('codebuild', region_name=self.region)
        
        # S3 bucket for analysis artifacts
        self.analysis_bucket = f"opsynth-analysis-{self.region}"
        
        # CodeBuild project name
        self.project_name = "opsynth-repo-analyzer"
        
        # Only ensure infrastructure if using default credentials (main account)
        # CodeBuild runs centrally in OpSynth account, not in user accounts
        if not aws_session:
            self._ensure_infrastructure()
    
    def _ensure_infrastructure(self):
        """Ensure S3 bucket and CodeBuild project exist."""
        # Skip infrastructure setup if AWS credentials are not configured
        try:
            # Quick test to see if credentials are valid
            self.s3_client.list_buckets()
        except Exception as e:
            print(f"⚠ AWS credentials not configured or invalid. Skipping infrastructure setup: {e}")
            return
        
        try:
            # Check if bucket exists
            self.s3_client.head_bucket(Bucket=self.analysis_bucket)
            print(f"✓ Analysis bucket exists: {self.analysis_bucket}")
        except ClientError:
            # Create bucket
            try:
                if self.region == 'us-east-1':
                    self.s3_client.create_bucket(Bucket=self.analysis_bucket)
                else:
                    self.s3_client.create_bucket(
                        Bucket=self.analysis_bucket,
                        CreateBucketConfiguration={'LocationConstraint': self.region}
                    )
                print(f"✓ Created analysis bucket: {self.analysis_bucket}")
            except Exception as e:
                print(f"⚠ Could not create bucket: {e}")
        
        # Upload analysis script to S3
        self._upload_analysis_script()
        
        # Ensure CodeBuild project exists
        self._ensure_codebuild_project()
    
    def _upload_analysis_script(self):
        """Upload the analyze_repo.py script to S3."""
        script_path = os.path.join(
            os.path.dirname(__file__),
            '..',
            '..',
            'scripts',
            'analyze_repo.py'
        )
        
        if not os.path.exists(script_path):
            print(f"⚠ Analysis script not found at {script_path}")
            return
        
        try:
            with open(script_path, 'r', encoding='utf-8') as f:
                script_content = f.read()
            
            self.s3_client.put_object(
                Bucket=self.analysis_bucket,
                Key='scripts/analyze_repo.py',
                Body=script_content.encode('utf-8'),
                ContentType='text/x-python'
            )
            print("✓ Uploaded analysis script to S3")
        except Exception as e:
            print(f"⚠ Could not upload script: {e}")
    
    def _ensure_codebuild_project(self):
        """Ensure CodeBuild project exists for analysis."""
        try:
            # Check if project exists
            response = self.codebuild_client.batch_get_projects(names=[self.project_name])
            if response['projects']:
                print(f"✓ CodeBuild project exists: {self.project_name}")
                # Always update the project with latest buildspec to ensure it's correct
                self._update_codebuild_project()
            else:
                print(f"→ CodeBuild project not found, creating: {self.project_name}")
                self._create_codebuild_project()
        except ClientError as e:
            print(f"⚠ Error checking CodeBuild project: {e}")
            # Try to create it anyway
            self._create_codebuild_project()
    
    def _update_codebuild_project(self):
        """Update existing CodeBuild project with latest buildspec."""
        try:
            # Load buildspec from file
            # Path: backend/api/core/services -> backend/codebuild
            buildspec_path = os.path.join(
                os.path.dirname(__file__),  # services
                '..',  # core
                '..',  # api
                '..',  # backend
                'codebuild',
                'analysis-buildspec.yml'
            )
            
            # Normalize path for Windows
            buildspec_path = os.path.normpath(buildspec_path)
            
            if os.path.exists(buildspec_path):
                with open(buildspec_path, 'r', encoding='utf-8') as f:
                    buildspec = f.read()
                
                # Update the project
                self.codebuild_client.update_project(
                    name=self.project_name,
                    source={
                        'type': 'GITHUB',
                        'location': 'https://github.com/placeholder/repo.git',
                        'buildspec': buildspec
                    }
                )
                print(f"✓ Updated CodeBuild project with latest buildspec")
            else:
                print(f"⚠ Buildspec file not found at {buildspec_path}")
        except Exception as e:
            print(f"⚠ Could not update CodeBuild project: {e}")
    
    def _create_codebuild_project(self):
        """Create CodeBuild project for repository analysis."""
        try:
            # Get or create service role
            iam_client = boto3.client('iam')
            role_name = 'OpSynthCodeBuildAnalysisRole'
            
            try:
                role = iam_client.get_role(RoleName=role_name)
                role_arn = role['Role']['Arn']
            except ClientError:
                # Create role
                trust_policy = {
                    "Version": "2012-10-17",
                    "Statement": [{
                        "Effect": "Allow",
                        "Principal": {"Service": "codebuild.amazonaws.com"},
                        "Action": "sts:AssumeRole"
                    }]
                }
                
                role = iam_client.create_role(
                    RoleName=role_name,
                    AssumeRolePolicyDocument=json.dumps(trust_policy),
                    Description='Role for OpSynth CodeBuild repository analysis'
                )
                role_arn = role['Role']['Arn']
                
                # Attach policies
                iam_client.attach_role_policy(
                    RoleName=role_name,
                    PolicyArn='arn:aws:iam::aws:policy/CloudWatchLogsFullAccess'
                )
                
                # Create inline policy for S3 access
                s3_policy = {
                    "Version": "2012-10-17",
                    "Statement": [{
                        "Effect": "Allow",
                        "Action": ["s3:GetObject", "s3:PutObject"],
                        "Resource": f"arn:aws:s3:::{self.analysis_bucket}/*"
                    }]
                }
                
                iam_client.put_role_policy(
                    RoleName=role_name,
                    PolicyName='S3AnalysisAccess',
                    PolicyDocument=json.dumps(s3_policy)
                )
                
                print(f"✓ Created IAM role: {role_name}")
                
                # Wait for role to propagate
                time.sleep(10)
            
            # Load buildspec from file
            # Path: backend/api/core/services -> backend/codebuild
            buildspec_path = os.path.join(
                os.path.dirname(__file__),  # services
                '..',  # core
                '..',  # api
                '..',  # backend
                'codebuild',
                'analysis-buildspec.yml'
            )
            
            # Normalize path for Windows
            buildspec_path = os.path.normpath(buildspec_path)
            
            if os.path.exists(buildspec_path):
                with open(buildspec_path, 'r', encoding='utf-8') as f:
                    buildspec = f.read()
                print(f"✓ Loaded buildspec from {buildspec_path}")
            else:
                # Fallback buildspec if file not found
                print(f"⚠ Buildspec file not found at {buildspec_path}, using embedded version")
                buildspec = """version: 0.2

phases:
  install:
    runtime-versions:
      python: 3.11
    commands:
      - echo "Installing Python dependencies..."
      - pip install --upgrade pip
      - pip install requests PyYAML
      
  pre_build:
    commands:
      - echo "Downloading analysis script from S3..."
      - aws s3 cp s3://${ANALYSIS_BUCKET}/scripts/analyze_repo.py ./analyze_repo.py
      - chmod +x analyze_repo.py
      - echo "Repository cloned to: $CODEBUILD_SRC_DIR"
      - ls -la $CODEBUILD_SRC_DIR
      
  build:
    commands:
      - echo "Running deep repository analysis..."
      - echo "Repository: $CODEBUILD_SOURCE_REPO_URL"
      - echo "Branch: $CODEBUILD_SOURCE_VERSION"
      - echo "App ID: $APP_ID"
      - python analyze_repo.py --repo-path $CODEBUILD_SRC_DIR --output analysis_result.json --app-id $APP_ID
      - echo "Analysis complete"
      - cat analysis_result.json
      
  post_build:
    commands:
      - echo "Uploading results to S3..."
      - aws s3 cp analysis_result.json s3://${ANALYSIS_BUCKET}/analyses/${APP_ID}/latest.json
      - echo "Results uploaded"

artifacts:
  files:
    - analysis_result.json

cache:
  paths:
    - '/root/.cache/pip/**/*'
"""
            
            self.codebuild_client.create_project(
                name=self.project_name,
                description='OpSynth repository analysis project',
                source={
                    'type': 'GITHUB',
                    'location': 'https://github.com/placeholder/repo.git',
                    'buildspec': buildspec
                },
                artifacts={
                    'type': 'S3',
                    'location': self.analysis_bucket,
                    'path': 'artifacts',
                    'namespaceType': 'BUILD_ID',
                    'packaging': 'ZIP'
                },
                environment={
                    'type': 'LINUX_CONTAINER',
                    'image': 'aws/codebuild/standard:7.0',
                    'computeType': 'BUILD_GENERAL1_SMALL',
                    'environmentVariables': [
                        {
                            'name': 'ANALYSIS_BUCKET',
                            'value': self.analysis_bucket,
                            'type': 'PLAINTEXT'
                        }
                    ]
                },
                serviceRole=role_arn,
                timeoutInMinutes=15,
                cache={
                    'type': 'LOCAL',
                    'modes': ['LOCAL_SOURCE_CACHE']
                }
            )
            
            print(f"✓ Created CodeBuild project: {self.project_name}")
            
        except Exception as e:
            print(f"⚠ Could not create CodeBuild project: {e}")
    
    async def analyze_repository_two_phase(
        self,
        app_id: str,
        repo_url: str,
        branch: str = 'main',
        github_token: Optional[str] = None,
        selected_component_path: Optional[str] = None
    ) -> Dict:
        """
        Two-phase repository analysis:
        
        Phase 1 (if no component selected):
            - Quick structure analysis using AI
            - Detect monorepo and standalone apps
            - Return options for user to choose
            - Store structure analysis in Firestore
        
        Phase 2 (if component selected OR single app):
            - Run CodeBuild on specific directory
            - Deep analysis of selected component only
            - Return comprehensive analysis
        
        Args:
            app_id: Application ID
            repo_url: GitHub repository URL
            branch: Branch to analyze
            github_token: GitHub access token
            selected_component_path: Path to analyze (e.g., "client/", "apps/web/")
            
        Returns:
            Structure analysis (phase 1) OR job info (phase 2)
        """
        from core.services.github_service import GitHubService
        from core.services.structure_analyzer import StructureAnalyzer
        from core.database.firebase import initialize_store
        
        # Extract owner/repo from URL
        parts = repo_url.rstrip('/').split('/')
        owner = parts[-2]
        repo = parts[-1].replace('.git', '')
        
        db = initialize_store()
        
        # PHASE 1: Structure Analysis (if no component selected)
        if not selected_component_path:
            print(f"🔍 Phase 1: Analyzing repository structure")
            
            try:
                github_service = GitHubService(github_token)
                structure_analyzer = StructureAnalyzer(github_service)
                
                structure_analysis = await structure_analyzer.analyze_structure(
                    owner=owner,
                    repo=repo,
                    branch=branch
                )
                
                # Store structure analysis in Firestore
                db.collection('applications').document(app_id).update({
                    'structureAnalysis': structure_analysis,
                    'analysis_phase': 'structure_complete',
                    'analysis_status': 'AWAITING_USER_CHOICE' if structure_analysis.get('requiresUserChoice') else 'READY_FOR_DEEP_ANALYSIS',
                    'codeAnalysisVersion': '4.0',  # New version for two-phase analysis
                    'structure_analyzed_at': datetime.utcnow().isoformat()
                })
                
                # If requires user choice, return structure analysis
                if structure_analysis.get('requiresUserChoice'):
                    print(f"✓ Structure analysis complete - user must choose component")
                    return {
                        'phase': 'structure',
                        'status': 'AWAITING_USER_CHOICE',
                        'structureAnalysis': structure_analysis,
                        'message': 'Multiple standalone applications detected. User must select which to deploy.'
                    }
                
                # If single app, proceed to phase 2 automatically
                print(f"✓ Single application detected - proceeding to deep analysis")
                # Fall through to phase 2
                
            except Exception as e:
                print(f"✗ Structure analysis failed: {str(e)}")
                # Fall back to old behavior
                return await self.analyze_repository(app_id, repo_url, branch, github_token)
        
        # PHASE 2: Deep Analysis with CodeBuild
        print(f"🔬 Phase 2: Deep analysis of {'selected component' if selected_component_path else 'repository'}")
        
        try:
            # Start CodeBuild build with component path
            env_vars = [
                {'name': 'APP_ID', 'value': app_id, 'type': 'PLAINTEXT'},
                {'name': 'ANALYSIS_BUCKET', 'value': self.analysis_bucket, 'type': 'PLAINTEXT'}
            ]
            
            if selected_component_path:
                env_vars.append({
                    'name': 'COMPONENT_PATH',
                    'value': selected_component_path,
                    'type': 'PLAINTEXT'
                })
            
            if github_token:
                env_vars.append({
                    'name': 'GITHUB_TOKEN',
                    'value': github_token,
                    'type': 'PLAINTEXT'
                })
            
            response = self.codebuild_client.start_build(
                projectName=self.project_name,
                sourceVersion=branch,
                sourceLocationOverride=repo_url,
                environmentVariablesOverride=env_vars
            )
            
            build_id = response['build']['id']
            build_arn = response['build']['arn']
            
            print(f"✓ Started CodeBuild deep analysis: {build_id}")
            
            # Store build info in Firestore
            db.collection('applications').document(app_id).update({
                'analysis_build_id': build_id,
                'analysis_build_arn': build_arn,
                'analysis_phase': 'deep_analysis',
                'analysis_status': 'IN_PROGRESS',
                'analysis_started_at': datetime.utcnow().isoformat(),
                'selected_component_path': selected_component_path,
                'codeAnalysisVersion': '4.0'
            })
            
            # Stream logs in background
            import asyncio
            asyncio.create_task(self._stream_build_logs(build_id, app_id))
            
            return {
                'phase': 'deep_analysis',
                'status': 'IN_PROGRESS',
                'build_id': build_id,
                'build_arn': build_arn,
                'component_path': selected_component_path,
                'message': f'Deep analysis started for {selected_component_path or "repository"}. Poll /applications/{app_id}/analysis/status for progress.'
            }
                
        except Exception as e:
            print(f"✗ Deep analysis failed: {str(e)}")
            raise

    async def analyze_repository(
        self,
        app_id: str,
        repo_url: str,
        branch: str = 'main',
        github_token: Optional[str] = None,
        component_path: Optional[str] = None
    ) -> Dict:
        """
        Trigger repository analysis in CodeBuild (non-blocking).
        
        DEPRECATED: Use analyze_repository_two_phase instead for better monorepo support.
        
        This method starts the CodeBuild job and returns immediately.
        The frontend should poll GET /applications/{app_id}/analysis/status
        to track progress.
        
        Args:
            app_id: Application ID
            repo_url: GitHub repository URL
            branch: Branch to analyze
            github_token: GitHub access token for private repos
            
        Returns:
            Job info dict (not the analysis result)
        """
        try:
            # Start CodeBuild build
            env_vars = [
                {'name': 'APP_ID', 'value': app_id, 'type': 'PLAINTEXT'},
                {'name': 'ANALYSIS_BUCKET', 'value': self.analysis_bucket, 'type': 'PLAINTEXT'}
            ]
            
            if github_token:
                env_vars.append({
                    'name': 'GITHUB_TOKEN',
                    'value': github_token,
                    'type': 'PLAINTEXT'
                })
            
            if component_path:
                env_vars.append({
                    'name': 'COMPONENT_PATH',
                    'value': component_path,
                    'type': 'PLAINTEXT'
                })
                print(f"  → Analyzing component at path: {component_path}")
            
            response = self.codebuild_client.start_build(
                projectName=self.project_name,
                sourceVersion=branch,
                sourceLocationOverride=repo_url,
                environmentVariablesOverride=env_vars
            )
            
            build_id = response['build']['id']
            build_arn = response['build']['arn']
            
            print(f"✓ Started CodeBuild analysis: {build_id}")
            
            # Store build info in Firestore (non-blocking)
            from core.database.firebase import initialize_store
            db = initialize_store()
            app_doc = db.collection('applications').document(app_id).get()
            existing_version = None
            if app_doc.exists:
                existing_version = app_doc.to_dict().get('codeAnalysisVersion')
            preserved_version = existing_version if existing_version in ('3.0', '4.0') else '2.0'
             
            db.collection('applications').document(app_id).update({
                'analysis_build_id': build_id,
                'analysis_build_arn': build_arn,
                'analysis_status': 'IN_PROGRESS',
                'analysis_started_at': datetime.utcnow().isoformat(),
                'codeAnalysisVersion': preserved_version
            })
            
            # Stream logs in background
            import asyncio
            asyncio.create_task(self._stream_build_logs(build_id, app_id))
            
            # Return immediately - don't wait for build to complete
            return {
                'status': 'IN_PROGRESS',
                'build_id': build_id,
                'build_arn': build_arn,
                'message': 'Analysis job started. Poll /applications/{app_id}/analysis/status for progress.'
            }
                
        except Exception as e:
            print(f"✗ Analysis failed: {str(e)}")
            
            # Fall back to GitHub API analyzer (v1.0)
            print("→ Falling back to GitHub API analyzer...")
            return await self._fallback_to_github_api(app_id, repo_url, branch, github_token)
    
    async def _stream_build_logs(self, build_id: str, app_id: str):
        """Stream CodeBuild logs to backend console in real-time."""
        import asyncio
        
        try:
            print(f"\n{'='*60}")
            print(f"📋 CodeBuild Logs - {app_id}")
            print(f"Build ID: {build_id}")
            print(f"{'='*60}\n")
            
            last_phase = None
            
            while True:
                # Check build status
                response = self.codebuild_client.batch_get_builds(ids=[build_id])
                
                if not response['builds']:
                    print("⚠ Build not found")
                    break
                
                build = response['builds'][0]
                status = build['buildStatus']
                current_phase = build.get('currentPhase')
                
                # Print phase changes
                if current_phase and current_phase != last_phase:
                    print(f"\n→ Phase: {current_phase}")
                    last_phase = current_phase
                
                # Print phase details and messages
                if build.get('phases'):
                    for phase in build['phases']:
                        if phase.get('contexts'):
                            for ctx in phase['contexts']:
                                msg = ctx.get('message', '')
                                if msg and msg.strip():
                                    print(f"  {msg}")
                
                # Check if build is complete
                if status in ['SUCCEEDED', 'FAILED', 'STOPPED', 'TIMED_OUT']:
                    print(f"\n{'='*60}")
                    print(f"Build Status: {status}")
                    print(f"{'='*60}\n")
                    
                    # Update Firestore
                    from core.database.firebase import initialize_store
                    db = initialize_store()
                    
                    if status == 'SUCCEEDED':
                        # Fetch results from S3
                        print(f"→ Fetching analysis results from S3...")
                        result = self._fetch_analysis_results(app_id)
                        if result:
                            db.collection('applications').document(app_id).update({
                                'codeAnalysis': result,
                                'analysis_status': 'COMPLETED',
                                'analysis_completed_at': datetime.utcnow().isoformat()
                            })
                            print(f"✓ Analysis completed successfully for {app_id}")
                        else:
                            print(f"✗ Failed to fetch results from S3")
                            db.collection('applications').document(app_id).update({
                                'analysis_status': 'FAILED',
                                'analysis_error': 'Failed to fetch results from S3',
                                'analysis_completed_at': datetime.utcnow().isoformat()
                            })
                    else:
                        print(f"✗ Build failed with status: {status}")
                        db.collection('applications').document(app_id).update({
                            'analysis_status': 'FAILED',
                            'analysis_error': f'Build {status}',
                            'analysis_completed_at': datetime.utcnow().isoformat()
                        })
                    
                    break
                
                # Wait before next check
                await asyncio.sleep(5)
                
        except Exception as e:
            print(f"✗ Error streaming logs: {e}")
            import traceback
            traceback.print_exc()
    
    async def _wait_for_build(self, build_id: str, timeout: int = 600) -> Dict:
        """
        Wait for CodeBuild build to complete.
        
        NOTE: This is now only used by background tasks, not by the API endpoint.
        
        Args:
            build_id: CodeBuild build ID
            timeout: Maximum wait time in seconds
            
        Returns:
            Build result dict
        """
        import asyncio
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            try:
                response = self.codebuild_client.batch_get_builds(ids=[build_id])
                build = response['builds'][0]
                
                status = build['buildStatus']
                
                if status in ['SUCCEEDED', 'FAILED', 'FAULT', 'TIMED_OUT', 'STOPPED']:
                    return {
                        'status': status,
                        'build': build,
                        'error': build.get('statusReason') if status != 'SUCCEEDED' else None
                    }
                
                # Still in progress
                await asyncio.sleep(5)
                
            except Exception as e:
                return {
                    'status': 'FAILED',
                    'error': str(e)
                }
        
        # Timeout
        return {
            'status': 'TIMED_OUT',
            'error': f'Build did not complete within {timeout} seconds'
        }
    
    async def poll_and_complete_analysis(self, app_id: str, build_id: str):
        """
        Background task to poll CodeBuild and update Firestore when complete.
        
        This runs asynchronously after the API returns to the client.
        
        Args:
            app_id: Application ID
            build_id: CodeBuild build ID
        """
        try:
            # Wait for build to complete
            result = await self._wait_for_build(build_id, timeout=900)  # 15 min max
            
            from core.database.firebase import initialize_store
            db = initialize_store()
            
            if result['status'] == 'SUCCEEDED':
                # Fetch analysis results from S3
                analysis = self._fetch_analysis_results(app_id)
                
                # Store in Firestore
                app_doc = db.collection('applications').document(app_id).get()
                existing_version = None
                if app_doc.exists:
                    existing_version = app_doc.to_dict().get('codeAnalysisVersion')
                preserved_version = existing_version if existing_version in ('3.0', '4.0') else '2.0'
                db.collection('applications').document(app_id).update({
                    'codeAnalysis': analysis,
                    'codeAnalysisVersion': preserved_version,
                    'analysis_status': 'COMPLETED',
                    'analysis_completed_at': datetime.utcnow().isoformat()
                })
                
                print(f"✓ Background analysis completed for {app_id}")
            else:
                # Build failed
                error_msg = result.get('error', 'Build failed')
                
                db.collection('applications').document(app_id).update({
                    'analysis_status': 'FAILED',
                    'analysis_error': error_msg,
                    'analysis_completed_at': datetime.utcnow().isoformat()
                })
                
                print(f"✗ Background analysis failed for {app_id}: {error_msg}")
                
        except Exception as e:
            print(f"✗ Background polling error for {app_id}: {str(e)}")
    
    def _fetch_analysis_results(self, app_id: str) -> Dict:
        """
        Fetch analysis results from S3.
        
        Args:
            app_id: Application ID
            
        Returns:
            Analysis result dict
        """
        try:
            response = self.s3_client.get_object(
                Bucket=self.analysis_bucket,
                Key=f'analyses/{app_id}/latest.json'
            )
            
            content = response['Body'].read().decode('utf-8')
            analysis = json.loads(content)
            
            print(f"✓ Fetched analysis results for {app_id}")
            return analysis
            
        except Exception as e:
            print(f"✗ Could not fetch analysis results: {e}")
            raise
    
    async def _fallback_to_github_api(
        self,
        app_id: str,
        repo_url: str,
        branch: str,
        github_token: Optional[str]
    ) -> Dict:
        """
        Fall back to AI-powered analyzer (v3.0), then rule-based (v1.0) if AI fails.
        
        Priority:
        1. AI-powered analysis (v3.0) — uses LLM to understand the repo
        2. Rule-based analysis (v1.0) — regex/keyword matching fallback
        
        Args:
            app_id: Application ID
            repo_url: Repository URL
            branch: Branch name
            github_token: GitHub token
            
        Returns:
            Analysis result dict
        """
        from core.services.github_service import GitHubService
        from core.database.firebase import initialize_store
        
        # Extract owner/repo from URL
        parts = repo_url.rstrip('/').split('/')
        owner = parts[-2]
        repo = parts[-1].replace('.git', '')
        
        # Try AI-powered analysis first (v3.0)
        try:
            from core.services.ai_code_analyzer import AICodeAnalyzer
            
            print("→ Using AI-powered analyzer (v3.0)")
            
            github_service = GitHubService(github_token)
            ai_analyzer = AICodeAnalyzer(github_service)
            
            analysis = await ai_analyzer.analyze_repository(
                owner=owner,
                repo=repo,
                branch=branch
            )
            
            # Store in Firestore with v3.0 marker
            db = initialize_store()
            db.collection('applications').document(app_id).update({
                'codeAnalysis': analysis,
                'codeAnalysisVersion': '3.0',
                'analysis_status': 'COMPLETED',
                'analysis_completed_at': datetime.utcnow().isoformat()
            })
            
            return analysis
            
        except Exception as e:
            print(f"✗ AI analysis failed: {str(e)}")
            print("→ Falling back to rule-based analyzer (v1.0)")
        
        # Fallback to rule-based analysis (v1.0)
        from core.services.code_analyzer import CodeAnalyzer
        
        github_service = GitHubService(github_token)
        analyzer = CodeAnalyzer(github_service)
        
        analysis = await analyzer.analyze_repository(
            owner=owner,
            repo=repo,
            branch=branch
        )
        
        # Store in Firestore with v1.0 marker
        db = initialize_store()
        db.collection('applications').document(app_id).update({
            'codeAnalysis': analysis,
            'codeAnalysisVersion': '1.0',
            'analysis_status': 'COMPLETED_FALLBACK',
            'analysis_completed_at': datetime.utcnow().isoformat()
        })
        
        return analysis
    
    def get_analysis_status(self, app_id: str) -> Dict:
        """
        Get current analysis status for an application.
        
        Args:
            app_id: Application ID
            
        Returns:
            Status dict with build info
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            return {'status': 'NOT_FOUND'}
        
        app_data = app_doc.to_dict()
        
        return {
            'status': app_data.get('analysis_status', 'UNKNOWN'),
            'build_id': app_data.get('analysis_build_id'),
            'started_at': app_data.get('analysis_started_at'),
            'completed_at': app_data.get('analysis_completed_at'),
            'error': app_data.get('analysis_error'),
            'version': app_data.get('codeAnalysisVersion', '1.0')
        }


# Import asyncio for async operations
import asyncio
