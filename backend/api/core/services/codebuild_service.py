"""
CodeBuild Service - Manages AWS CodeBuild projects for building applications.

Replaces local subprocess builds with AWS CodeBuild for:
- Better isolation and security
- Consistent build environments
- Build log streaming via CloudWatch
- Automatic artifact upload to S3
"""

import boto3
import json
import asyncio
import zipfile
import os
import io
from typing import Dict, List, Optional, Callable
from datetime import datetime
from pathlib import Path
from .deployment_inference import infer_node_deployment_strategy


class CodeBuildService:
    """
    Service for managing AWS CodeBuild projects and builds.
    
    Supports:
    - Creating CodeBuild projects per application
    - Generating buildspec.yml based on framework detection
    - Starting and monitoring builds
    - Streaming build logs to frontend via WebSocket
    - Uploading build artifacts to S3
    """
    
    def __init__(self, session: Optional[boto3.Session] = None):
        """
        Initialize CodeBuild service.
        
        Args:
            session: boto3 Session (user's tenant account)
        """
        self.session = session or boto3.Session()
        self.codebuild = self.session.client('codebuild')
        self.s3 = self.session.client('s3')
        self.iam = self.session.client('iam')
        self.logs_client = self.session.client('logs')
        self.region = self.session.region_name or 'us-east-1'
    
    # ── IAM Role Management ─────────────────────────────────────────────
    
    async def ensure_codebuild_role(self) -> str:
        """
        Ensure the CodeBuild service role exists in the tenant account.
        Creates it if it doesn't exist.
        
        Returns:
            IAM role ARN
        """
        role_name = 'opsynth-codebuild-role'
        
        try:
            role = self.iam.get_role(RoleName=role_name)
            print(f"✓ CodeBuild role exists: {role_name}")
            return role['Role']['Arn']
        except self.iam.exceptions.NoSuchEntityException:
            pass
        
        print(f"→ Creating CodeBuild IAM role: {role_name}")
        
        # Trust policy — allows CodeBuild to assume this role
        trust_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "codebuild.amazonaws.com"},
                    "Action": "sts:AssumeRole"
                }
            ]
        }
        
        # Create the role
        response = self.iam.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="OpSynth CodeBuild service role for building applications",
            Tags=[
                {'Key': 'opsynth:managed', 'Value': 'true'},
            ]
        )
        
        role_arn = response['Role']['Arn']
        
        # Attach permissions policy
        permissions_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "CloudWatchLogs",
                    "Effect": "Allow",
                    "Action": [
                        "logs:CreateLogGroup",
                        "logs:CreateLogStream",
                        "logs:PutLogEvents"
                    ],
                    "Resource": "arn:aws:logs:*:*:log-group:/opsynth/*"
                },
                {
                    "Sid": "S3Access",
                    "Effect": "Allow",
                    "Action": [
                        "s3:GetObject",
                        "s3:PutObject",
                        "s3:GetBucketLocation",
                        "s3:ListBucket",
                        "s3:GetBucketAcl"
                    ],
                    "Resource": [
                        "arn:aws:s3:::opsynth-*",
                        "arn:aws:s3:::opsynth-*/*"
                    ]
                }
            ]
        }
        
        self.iam.put_role_policy(
            RoleName=role_name,
            PolicyName='opsynth-codebuild-permissions',
            PolicyDocument=json.dumps(permissions_policy)
        )
        
        # IAM roles need a few seconds to propagate
        print(f"  ⏱ Waiting for IAM role propagation...")
        await asyncio.sleep(10)
        
        print(f"✓ CodeBuild role created: {role_arn}")
        return role_arn
    
    # ── Artifacts Bucket Management ──────────────────────────────────────
    
    async def ensure_artifacts_bucket(self) -> str:
        """
        Ensure the build artifacts S3 bucket exists in the tenant account.
        Creates it if it doesn't exist.
        
        Uses the AWS account ID in the bucket name to ensure global uniqueness
        across tenants (S3 bucket names are globally unique).
        
        Returns:
            Bucket name
        """
        # Get the AWS account ID for this tenant session
        try:
            sts = self.session.client('sts')
            account_id = sts.get_caller_identity()['Account']
        except Exception:
            account_id = "shared"
        
        bucket_name = f"opsynth-build-{account_id}-{self.region}"
        
        try:
            self.s3.head_bucket(Bucket=bucket_name)
            return bucket_name
        except Exception:
            pass
        
        print(f"→ Creating artifacts bucket: {bucket_name}")
        
        try:
            if self.region == 'us-east-1':
                self.s3.create_bucket(Bucket=bucket_name)
            else:
                self.s3.create_bucket(
                    Bucket=bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': self.region}
                )
            
            # Block public access
            self.s3.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': True,
                    'RestrictPublicBuckets': True,
                }
            )
            
            # Set lifecycle policy to auto-delete old builds (30 days)
            self.s3.put_bucket_lifecycle_configuration(
                Bucket=bucket_name,
                LifecycleConfiguration={
                    'Rules': [{
                        'ID': 'cleanup-old-builds',
                        'Status': 'Enabled',
                        'Filter': {'Prefix': ''},
                        'Expiration': {'Days': 30},
                    }]
                }
            )
            
            print(f"✓ Artifacts bucket created: {bucket_name}")
            return bucket_name
            
        except Exception as e:
            # Bucket might already exist (race condition)
            if 'BucketAlreadyOwnedByYou' in str(e):
                return bucket_name
            raise
    
    # ── Source Upload ────────────────────────────────────────────────────
    
    def upload_source(
        self,
        local_dir: str,
        app_id: str,
        artifacts_bucket: str,
    ) -> str:
        """
        Zip the patched source directory and upload to S3.
        
        Args:
            local_dir: Path to the cloned + patched source directory
            app_id: Application ID
            artifacts_bucket: S3 bucket for build artifacts
            
        Returns:
            S3 key of the uploaded source zip
        """
        timestamp = int(datetime.utcnow().timestamp())
        s3_key = f"source/{app_id}/{timestamp}.zip"
        
        print(f"→ Zipping source from {local_dir}...")
        
        # Create zip in memory
        zip_buffer = io.BytesIO()
        source_path = Path(local_dir)
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_path in source_path.rglob('*'):
                if file_path.is_file():
                    # Skip node_modules and .git
                    relative = file_path.relative_to(source_path)
                    parts = relative.parts
                    if 'node_modules' in parts or '.git' in parts:
                        continue
                    # Convert Windows backslashes to forward slashes for Linux
                    arcname = str(relative).replace('\\', '/')
                    zf.write(file_path, arcname)
        
        zip_buffer.seek(0)
        zip_size_mb = len(zip_buffer.getvalue()) / (1024 * 1024)
        
        print(f"  Zip size: {zip_size_mb:.1f} MB")
        print(f"→ Uploading to s3://{artifacts_bucket}/{s3_key}")
        
        self.s3.upload_fileobj(
            zip_buffer,
            artifacts_bucket,
            s3_key,
        )
        
        print(f"✓ Source uploaded to S3")
        
        return s3_key
    
    # ── Project Management ───────────────────────────────────────────────
    
    async def create_or_update_project(
        self,
        app_id: str,
        artifacts_bucket: str,
        source_s3_key: str,
        output_bucket: str,
        build_config: Dict,
        role_arn: str,
    ) -> Dict:
        """
        Create or update a CodeBuild project for an application.
        Uses S3 as the source (patched source zip uploaded by upload_source()).
        
        Args:
            app_id: Application ID
            artifacts_bucket: S3 bucket containing the source zip
            source_s3_key: S3 key of the source zip
            output_bucket: S3 bucket for build output (static hosting bucket)
            build_config: Build configuration (framework, commands, etc.)
            role_arn: IAM role ARN for CodeBuild
            
        Returns:
            CodeBuild project details
        """
        project_name = f"opsynth-build-{app_id}"
        buildspec = self._generate_buildspec(build_config)
        
        project_params = dict(
            name=project_name,
            description=f"OpSynth build project for app {app_id}",
            source={
                'type': 'S3',
                'location': f"{artifacts_bucket}/{source_s3_key}",
                'buildspec': buildspec,
            },
            artifacts={
                'type': 'S3',
                'location': output_bucket,
                'name': '/',
                'packaging': 'NONE',  # Extract files directly (no zip)
                'overrideArtifactName': True,
                'encryptionDisabled': True,  # Disable encryption to avoid KMS issues with CloudFront
            },
            cache={
                'type': 'LOCAL',
                'modes': ['LOCAL_SOURCE_CACHE', 'LOCAL_CUSTOM_CACHE'],
            },
            environment={
                'type': 'LINUX_CONTAINER',
                'image': 'aws/codebuild/amazonlinux2-x86_64-standard:5.0',
                'computeType': 'BUILD_GENERAL1_SMALL',
                'environmentVariables': [
                    # Default environment variables
                    {'name': 'APP_ID', 'value': app_id, 'type': 'PLAINTEXT'},
                    {'name': 'NEXT_DISABLE_FONT_OPTIMIZATION', 'value': '1', 'type': 'PLAINTEXT'},
                    # Add custom environment variables from build_config
                    *build_config.get('environment_variables', []),
                ],
            },
            serviceRole=role_arn,
            timeoutInMinutes=15,
            tags=[
                {'key': 'opsynth:app_id', 'value': app_id},
                {'key': 'opsynth:managed', 'value': 'true'},
            ],
            logsConfig={
                'cloudWatchLogs': {
                    'status': 'ENABLED',
                    'groupName': f'/opsynth/builds/{app_id}',
                    'streamName': 'build-log',
                }
            },
        )
        
        try:
            response = self.codebuild.create_project(**project_params)
            project = response.get('project', {})
            print(f"✓ CodeBuild project created: {project_name}")
            
            return {
                "project_name": project_name,
                "project_arn": project.get('arn'),
                "created": True,
            }
            
        except self.codebuild.exceptions.ResourceAlreadyExistsException:
            # Project exists — update it with new source location
            print(f"→ Updating existing CodeBuild project: {project_name}")
            
            response = self.codebuild.update_project(**project_params)
            project = response.get('project', {})
            
            return {
                "project_name": project_name,
                "project_arn": project.get('arn'),
                "created": False,
            }
    
    # ── Build Execution ──────────────────────────────────────────────────
    
    async def start_build(
        self,
        app_id: str,
        status_callback: Optional[Callable] = None,
        agent_name: str = "build_agent",
    ) -> Dict:
        """
        Start a build in CodeBuild and monitor until completion.
        
        Args:
            app_id: Application ID
            status_callback: Callback for real-time status updates via WebSocket
            agent_name: Name of the calling agent for status messages
            
        Returns:
            Build result with status and artifacts location
        """
        project_name = f"opsynth-build-{app_id}"
        
        try:
            response = self.codebuild.start_build(projectName=project_name)
            build = response.get('build', {})
            build_id = build.get('id')
            
            print(f"→ CodeBuild started: {build_id}")
            
            if status_callback:
                await status_callback(agent_name, "building",
                                      f"Build started in AWS CodeBuild")
            
            # Monitor build progress and stream logs
            result = await self._monitor_build(build_id, status_callback, agent_name=agent_name)
            return result
            
        except Exception as e:
            print(f"✗ CodeBuild start failed: {e}")
            if status_callback:
                await status_callback(agent_name, "error",
                                      f"CodeBuild failed: {str(e)}")
            raise
    
    async def _monitor_build(
        self,
        build_id: str,
        status_callback: Optional[Callable] = None,
        poll_interval: int = 5,
        max_wait: int = 900,  # 15 minutes
        agent_name: str = "build_agent",
    ) -> Dict:
        """
        Monitor a CodeBuild build until completion.
        Polls build status and streams CloudWatch logs to the status callback.
        """
        start_time = asyncio.get_event_loop().time()
        next_log_token = None  # For CloudWatch log pagination
        last_phase = None
        
        # Phase progress mapping (approximate percentages)
        phase_progress = {
            'SUBMITTED': 60,
            'QUEUED': 62,
            'PROVISIONING': 64,
            'DOWNLOAD_SOURCE': 66,
            'INSTALL': 70,
            'PRE_BUILD': 73,
            'BUILD': 76,
            'POST_BUILD': 80,
            'UPLOAD_ARTIFACTS': 83,
            'FINALIZING': 85,
            'COMPLETED': 88,
        }
        
        phase_labels = {
            'SUBMITTED': 'Build submitted',
            'QUEUED': 'Build queued...',
            'PROVISIONING': 'Provisioning build environment...',
            'DOWNLOAD_SOURCE': 'Downloading source from S3...',
            'INSTALL': 'Installing dependencies...',
            'PRE_BUILD': 'Pre-build steps...',
            'BUILD': 'Building application...',
            'POST_BUILD': 'Post-build cleanup...',
            'UPLOAD_ARTIFACTS': 'Uploading build artifacts to S3...',
            'FINALIZING': 'Finalizing build...',
            'COMPLETED': 'Build completed!',
        }
        
        while True:
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > max_wait:
                raise Exception(f"Build timed out after {max_wait}s")
            
            try:
                response = self.codebuild.batch_get_builds(ids=[build_id])
                builds = response.get('builds', [])
                
                if not builds:
                    raise Exception(f"Build not found: {build_id}")
                
                build = builds[0]
                build_status = build.get('buildStatus', 'IN_PROGRESS')
                current_phase = build.get('currentPhase', 'UNKNOWN')
                
                # Send phase update if phase changed
                if current_phase != last_phase and status_callback:
                    label = phase_labels.get(current_phase, current_phase)
                    progress = phase_progress.get(current_phase, 75)
                    await status_callback(agent_name, "building", 
                                          f"CodeBuild: {label}")
                    last_phase = current_phase
                
                # Stream CloudWatch logs
                next_log_token = await self._stream_build_logs(
                    build, next_log_token, status_callback, agent_name=agent_name
                )
                
                # Check if build is complete
                if build_status in ['SUCCEEDED', 'FAILED', 'FAULT', 'TIMED_OUT', 'STOPPED']:
                    if build_status == 'SUCCEEDED':
                        artifacts = build.get('artifacts', {})
                        
                        if status_callback:
                            await status_callback(agent_name, "built",
                                                  "Build completed successfully in AWS!")
                        
                        print(f"✓ CodeBuild succeeded: {build_id}")
                        
                        return {
                            "build_id": build_id,
                            "status": "success",
                            "artifacts_location": artifacts.get('location'),
                            "phases": [
                                {
                                    "name": p.get('phaseType'),
                                    "status": p.get('phaseStatus', 'UNKNOWN'),
                                    "duration_seconds": p.get('durationInSeconds', 0),
                                }
                                for p in build.get('phases', [])
                            ]
                        }
                    else:
                        # Build failed — extract error message from phases
                        error_msg = f"Build {build_status}"
                        for phase in build.get('phases', []):
                            if phase.get('phaseStatus') == 'FAILED':
                                contexts = phase.get('contexts', [])
                                if contexts:
                                    error_msg = contexts[0].get('message', error_msg)
                                break
                        
                        # Dump last N log lines for debugging
                        try:
                            logs_info = build.get('logs', {})
                            lg = logs_info.get('groupName')
                            ls = logs_info.get('streamName')
                            if lg and ls:
                                log_resp = self.logs_client.get_log_events(
                                    logGroupName=lg, logStreamName=ls,
                                    startFromHead=False, limit=50
                                )
                                print("\n" + "="*60)
                                print("  DOCKER BUILD LOG (last 50 lines)")
                                print("="*60)
                                for evt in log_resp.get('events', []):
                                    print(f"  {evt.get('message', '').rstrip()}")
                                print("="*60 + "\n")
                        except Exception as log_err:
                            print(f"  ⚠ Could not fetch build logs: {log_err}")
                        
                        raise Exception(error_msg)
                
            except Exception as e:
                # Re-raise actual build failures and timeouts
                error_str = str(e).lower()
                if any(keyword in error_str for keyword in [
                    'timed out', 'build failed', 'build fault', 'build timed_out',
                    'build stopped', 'build not found', 'no aws session',
                    'error while executing command'
                ]):
                    raise
                print(f"⚠ Error polling build status: {e}")
            
            await asyncio.sleep(poll_interval)
    
    async def _stream_build_logs(
        self,
        build: Dict,
        next_token: Optional[str],
        status_callback: Optional[Callable] = None,
        agent_name: str = "build_agent",
    ) -> Optional[str]:
        """
        Stream build logs from CloudWatch to the status callback.
        Uses forward token for proper pagination.
        
        Returns:
            Next forward token for pagination
        """
        try:
            logs = build.get('logs', {})
            log_group = logs.get('groupName')
            log_stream = logs.get('streamName')
            
            if not log_group or not log_stream:
                return next_token
            
            # Fetch log events with pagination
            params = {
                'logGroupName': log_group,
                'logStreamName': log_stream,
                'startFromHead': True,
            }
            if next_token:
                params['nextToken'] = next_token
            
            response = self.logs_client.get_log_events(**params)
            events = response.get('events', [])
            new_token = response.get('nextForwardToken')
            
            for event in events:
                message = event.get('message', '').strip()
                if message and status_callback:
                    # Print all log lines including [Container] for visibility
                    # Clean up [Container] prefix for display
                    display_msg = message
                    if '[Container]' in message:
                        # Extract just the useful part after timestamp
                        parts = message.split(' ', 4)
                        if len(parts) >= 5:
                            display_msg = parts[-1]
                        # Print to server console for debugging
                        print(f"  [BUILD] {message[:200]}")
                    if len(display_msg) > 1:
                        lower = display_msg.lower()
                        if "docker build" in lower or "docker push" in lower:
                            prefix = "[DOCKER]"
                        elif any(x in lower for x in ("npm ", "yarn ", "pnpm ")):
                            prefix = "[NPM]"
                        elif "running command" in lower:
                            prefix = "[RUN]"
                        else:
                            prefix = "[BUILD]"
                        await status_callback(
                            agent_name, "building",
                            f"{prefix} {display_msg[:300]}"
                        )
                # Persist raw line to local disk (robust load to avoid package shadowing)
                try:
                    import importlib.util
                    _lp = None
                    for _p in Path(__file__).resolve().parents:
                        _c = _p / "core" / "log_artifacts.py"
                        if _c.exists():
                            _lp = _c
                            break
                    if _lp:
                        _sp = importlib.util.spec_from_file_location("log_artifacts", _lp)
                        _lm = importlib.util.module_from_spec(_sp)
                        _sp.loader.exec_module(_lm)
                        _lm.write_codebuild_log("unknown-project", "unknown-app",
                                                build.get('id', 'unknown'), message)
                except Exception:
                    pass
            
            return new_token
            
        except self.logs_client.exceptions.ResourceNotFoundException:
            # Log stream doesn't exist yet — build hasn't started writing logs
            return next_token
        except Exception:
            # Log streaming is best-effort
            return next_token
    
    # ── Buildspec Generation ─────────────────────────────────────────────
    
    def _generate_buildspec(self, build_config: Dict) -> str:
        """
        Generate a buildspec.yml based on the application framework.
        
        Priority:
        1. Use AI-generated buildspec from analysis if available AND no component_path
        2. Fall back to template-based generation (required for monorepos)
        
        Args:
            build_config: Build configuration with framework, build_command, output_directory, ai_buildspec, component_path
            
        Returns:
            buildspec.yml content as YAML string
        """
        component_path = build_config.get('component_path', '').rstrip('/')
        requires_build = build_config.get('requires_build')
        requires_install = build_config.get('requires_install')
        
        # Check if AI generated a custom buildspec
        ai_buildspec = build_config.get('ai_buildspec')
        
        # Always prefer AI-generated buildspec when available
        # The AI Build Planner is now monorepo-aware and handles component paths
        if ai_buildspec and isinstance(ai_buildspec, str) and len(ai_buildspec) > 50 and requires_build is not False:
            print(f"  → Using AI-generated buildspec")
            return ai_buildspec
        
        # Fall back to template-based generation
        if component_path:
            print(f"  → Using template-based buildspec (monorepo with component: {component_path})")
        else:
            print(f"  → Using template-based buildspec")
        
        framework = build_config.get('framework', '').lower()
        build_command = build_config.get('build_command')
        install_command = build_config.get('install_command')
        output_directory = build_config.get('output_directory', 'build')
        node_version = build_config.get('node_version', '18')
        component_path = build_config.get('component_path', '').rstrip('/')
        static_source_dir = build_config.get('static_source_dir') or output_directory or '.'

        if requires_build is None:
            inferred = infer_node_deployment_strategy(
                package_json=None,
                framework_hint=framework,
                api_routes=build_config.get('api_routes', False),
                has_backend=build_config.get('has_backend', False),
                existing_paths=[path for path in [output_directory, f"{output_directory}/index.html"] if path],
                lockfiles=[build_config.get('lockfile')] if build_config.get('lockfile') else [],
            )
            requires_build = bool(build_command)
            requires_install = bool(install_command) and requires_build
            if inferred.get("project_type") in ("pure_static", "prebuilt_static") and not build_command:
                requires_build = False
                requires_install = False
                static_source_dir = inferred.get("static_source_dir") or static_source_dir
        
        # Framework-specific overrides
        if 'next' in framework:
            output_directory = build_config.get('output_directory', 'out')
        elif 'vite' in framework or 'react' in framework:
            output_directory = build_config.get('output_directory', 'dist')
        elif 'vue' in framework:
            output_directory = build_config.get('output_directory', 'dist')
        elif 'angular' in framework:
            output_directory = build_config.get('output_directory', 'dist')
        
        # Build cd command if component_path is specified
        if component_path:
            cd_command = f"cd $CODEBUILD_SRC_DIR/{component_path}"
            working_dir_display = component_path
        else:
            cd_command = "cd $CODEBUILD_SRC_DIR"
            working_dir_display = "repository root"
        
        # Adjust output directory path if component_path is specified
        artifacts_base_dir = f"{component_path}/{output_directory}" if component_path else output_directory
        
        # Cache path for node_modules
        cache_path = f"{component_path}/node_modules/**/*" if component_path else "node_modules/**/*"

        if requires_build is False:
            if static_source_dir in (".", ""):
                artifacts_base_dir = component_path or "."
            else:
                artifacts_base_dir = f"{component_path}/{static_source_dir}" if component_path else static_source_dir
            return f"""version: 0.2

phases:
  install:
    commands:
      - echo "No dependency installation required"
  build:
    commands:
      - echo "No build step required; publishing static files directly"

artifacts:
  files:
    - '**/*'
  base-directory: '{artifacts_base_dir}'
  discard-paths: no
"""

        if not build_command:
            build_command = "npm run build"

        if requires_install is False:
            install_block = """      - echo "Dependency installation skipped"
"""
        else:
            install_cmd = install_command or "npm install"
            install_block = f"""      - echo "Installing dependencies..."
      - echo "Cleaning npm cache..."
      - npm cache clean --force || true
      - echo "Running {install_cmd}..."
      - {install_cmd} --legacy-peer-deps || {install_cmd}
      - echo "Verifying installation..."
      - npm list --depth=0 || true
"""
        
        # Build the YAML manually (no PyYAML dependency needed)
        buildspec = f"""version: 0.2

phases:
  install:
    runtime-versions:
      nodejs: {node_version}
    commands:
      - echo "Working directory {working_dir_display}"
      - {cd_command}
{install_block}
  pre_build:
    commands:
      - {cd_command}
      - echo "Node version $(node --version)"
      - echo "NPM version $(npm --version)"
      - echo "Framework {framework}"
  build:
    commands:
      - {cd_command}
      - echo "Building with {build_command}..."
      - export NODE_ENV=production
      - {build_command}
  post_build:
    commands:
      - {cd_command}
      - echo "Build completed"
      - echo "Output directory {output_directory}"
      - ls -la {output_directory}/ || echo "Output directory listing failed"

artifacts:
  files:
    - '**/*'
  base-directory: '{artifacts_base_dir}'
  discard-paths: no

cache:
  paths:
    - '{cache_path}'
"""
        return buildspec
    
    # ── Build History ────────────────────────────────────────────────────
    
    async def get_build_history(
        self,
        app_id: str,
        max_results: int = 10
    ) -> List[Dict]:
        """
        Get build history for an application.
        
        Args:
            app_id: Application ID
            max_results: Maximum number of builds to return
            
        Returns:
            List of build summaries
        """
        project_name = f"opsynth-build-{app_id}"
        
        try:
            response = self.codebuild.list_builds_for_project(
                projectName=project_name,
                sortOrder='DESCENDING',
            )
            
            build_ids = response.get('ids', [])[:max_results]
            
            if not build_ids:
                return []
            
            builds_response = self.codebuild.batch_get_builds(ids=build_ids)
            builds = builds_response.get('builds', [])
            
            return [
                {
                    "build_id": build.get('id'),
                    "status": build.get('buildStatus'),
                    "start_time": build.get('startTime', '').isoformat() if build.get('startTime') else None,
                    "end_time": build.get('endTime', '').isoformat() if build.get('endTime') else None,
                    "source_version": build.get('sourceVersion'),
                    "artifacts_location": build.get('artifacts', {}).get('location'),
                }
                for build in builds
            ]
            
        except Exception as e:
            print(f"⚠ Failed to get build history: {e}")
            return []
    
    async def delete_build_project(self, app_id: str):
        """Delete a CodeBuild project."""
        project_name = f"opsynth-build-{app_id}"
        
        try:
            self.codebuild.delete_project(name=project_name)
            print(f"✓ CodeBuild project deleted: {project_name}")
        except Exception as e:
            print(f"⚠ Failed to delete CodeBuild project: {e}")

    async def reset_build_environment(self, app_id: str, clean_artifacts: bool = True):
        """
        Reset/clean the CodeBuild environment for an application.
        
        This will:
        - Delete the CodeBuild project (forces recreation with fresh config)
        - Optionally clean up old build artifacts from S3
        - Clear CloudWatch log groups
        
        Args:
            app_id: Application ID
            clean_artifacts: Whether to delete old artifacts from S3
        """
        project_name = f"opsynth-build-{app_id}"
        
        print(f"🧹 Resetting CodeBuild environment for {app_id}...")
        
        # 1. Delete CodeBuild project
        try:
            self.codebuild.delete_project(name=project_name)
            print(f"  ✓ Deleted CodeBuild project: {project_name}")
        except self.codebuild.exceptions.ResourceNotFoundException:
            print(f"  ℹ CodeBuild project doesn't exist: {project_name}")
        except Exception as e:
            print(f"  ⚠ Failed to delete CodeBuild project: {e}")
        
        # 2. Clean up S3 artifacts
        if clean_artifacts:
            try:
                artifacts_bucket = await self.ensure_artifacts_bucket()
                
                # Delete source uploads
                source_prefix = f"source/{app_id}/"
                print(f"  → Cleaning S3 artifacts: s3://{artifacts_bucket}/{source_prefix}")
                
                paginator = self.s3.get_paginator('list_objects_v2')
                pages = paginator.paginate(Bucket=artifacts_bucket, Prefix=source_prefix)
                
                objects_to_delete = []
                for page in pages:
                    if 'Contents' in page:
                        objects_to_delete.extend([{'Key': obj['Key']} for obj in page['Contents']])
                
                if objects_to_delete:
                    # Delete in batches of 1000 (S3 limit)
                    for i in range(0, len(objects_to_delete), 1000):
                        batch = objects_to_delete[i:i+1000]
                        self.s3.delete_objects(
                            Bucket=artifacts_bucket,
                            Delete={'Objects': batch}
                        )
                    print(f"  ✓ Deleted {len(objects_to_delete)} artifact files from S3")
                else:
                    print(f"  ℹ No artifacts found in S3")
                    
            except Exception as e:
                print(f"  ⚠ Failed to clean S3 artifacts: {e}")
        
        # 3. Delete CloudWatch log group
        try:
            log_group = f'/opsynth/builds/{app_id}'
            self.logs_client.delete_log_group(logGroupName=log_group)
            print(f"  ✓ Deleted CloudWatch log group: {log_group}")
        except self.logs_client.exceptions.ResourceNotFoundException:
            print(f"  ℹ CloudWatch log group doesn't exist: {log_group}")
        except Exception as e:
            print(f"  ⚠ Failed to delete log group: {e}")
        
        print(f"✓ CodeBuild environment reset complete for {app_id}")
        
        return {
            "status": "success",
            "message": f"CodeBuild environment reset for {app_id}",
            "next_deployment_will_recreate": True
        }
    
    async def clear_build_cache(self, app_id: str):
        """
        Clear the build cache for an application.
        This forces a fresh build without cached node_modules.
        
        Args:
            app_id: Application ID
        """
        project_name = f"opsynth-build-{app_id}"
        
        print(f"🧹 Clearing build cache for {app_id}...")
        
        try:
            # Update project to disable cache temporarily
            response = self.codebuild.batch_get_projects(names=[project_name])
            
            if not response['projects']:
                print(f"  ℹ CodeBuild project doesn't exist: {project_name}")
                return {"status": "not_found", "message": "Project doesn't exist"}
            
            project = response['projects'][0]
            
            # Update with cache disabled
            self.codebuild.update_project(
                name=project_name,
                cache={'type': 'NO_CACHE'}
            )
            print(f"  ✓ Disabled cache for project: {project_name}")
            
            # Re-enable cache with LOCAL mode (this clears the old cache)
            self.codebuild.update_project(
                name=project_name,
                cache={
                    'type': 'LOCAL',
                    'modes': ['LOCAL_SOURCE_CACHE', 'LOCAL_CUSTOM_CACHE'],
                }
            )
            print(f"  ✓ Re-enabled cache (old cache cleared)")
            
            return {
                "status": "success",
                "message": f"Build cache cleared for {app_id}",
                "next_build_will_be_fresh": True
            }
            
        except Exception as e:
            print(f"  ✗ Failed to clear cache: {e}")
            return {
                "status": "error",
                "message": str(e)
            }
