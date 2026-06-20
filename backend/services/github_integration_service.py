"""GitHub Integration Service for CI/CD workflows and repository management."""

import os
import yaml
from typing import Optional, Dict, Any
from datetime import datetime
import boto3
from botocore.exceptions import ClientError

from core.models import DeploymentSpecification, AppType, GitHubIntegration


class GitHubIntegrationService:
    """GitHub API integration for CI/CD workflows."""
    
    def __init__(self, secrets_manager_region: str = "us-east-1"):
        """
        Initialize GitHub Integration Service.
        
        Args:
            secrets_manager_region: AWS region for Secrets Manager
        """
        self.secrets_client = boto3.client('secretsmanager', region_name=secrets_manager_region)
    
    async def store_oauth_token(
        self, 
        user_id: str, 
        token: str
    ) -> str:
        """
        Securely store encrypted OAuth token in AWS Secrets Manager.
        
        Args:
            user_id: User identifier
            token: GitHub OAuth token
            
        Returns:
            Secret ARN reference for storage in Firestore
            
        Raises:
            Exception: If secret storage fails
        """
        secret_name = f"github-token-{user_id}"
        
        try:
            response = self.secrets_client.create_secret(
                Name=secret_name,
                Description=f"GitHub OAuth token for user {user_id}",
                SecretString=token
            )
            return response['ARN']
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceExistsException':
                # Update existing secret
                response = self.secrets_client.update_secret(
                    SecretId=secret_name,
                    SecretString=token
                )
                return response['ARN']
            raise
    
    async def retrieve_oauth_token(
        self,
        token_ref: str
    ) -> str:
        """
        Retrieve OAuth token from AWS Secrets Manager.
        
        Args:
            token_ref: Secret ARN or name
            
        Returns:
            Decrypted OAuth token
        """
        try:
            response = self.secrets_client.get_secret_value(SecretId=token_ref)
            return response['SecretString']
        except ClientError as e:
            raise Exception(f"Failed to retrieve GitHub token: {str(e)}")
    
    async def generate_workflow(
        self, 
        spec: DeploymentSpecification
    ) -> str:
        """
        Generate GitHub Actions workflow YAML from deployment specification.
        
        Args:
            spec: Deployment specification
            
        Returns:
            Valid GitHub Actions workflow YAML
        """
        app_type = spec.intent.app_type
        
        # Build workflow structure based on app type
        workflow = {
            'name': 'Deploy to AWS',
            'on': {
                'push': {
                    'branches': ['main', 'master']
                },
                'workflow_dispatch': {}
            },
            'env': {
                'AWS_REGION': spec.intent.configuration.get('region', 'us-east-1')
            },
            'jobs': {
                'deploy': {
                    'runs-on': 'ubuntu-latest',
                    'steps': []
                }
            }
        }
        
        # Common steps
        steps = workflow['jobs']['deploy']['steps']
        
        # Checkout code
        steps.append({
            'name': 'Checkout code',
            'uses': 'actions/checkout@v3'
        })
        
        # Configure AWS credentials
        steps.append({
            'name': 'Configure AWS credentials',
            'uses': 'aws-actions/configure-aws-credentials@v2',
            'with': {
                'aws-access-key-id': '${{ secrets.AWS_ACCESS_KEY_ID }}',
                'aws-secret-access-key': '${{ secrets.AWS_SECRET_ACCESS_KEY }}',
                'aws-region': '${{ env.AWS_REGION }}'
            }
        })
        
        # Add app-type specific steps
        if app_type == AppType.NODEJS:
            self._add_nodejs_steps(steps, spec)
        elif app_type == AppType.PYTHON:
            self._add_python_steps(steps, spec)
        elif app_type == AppType.JAVA:
            self._add_java_steps(steps, spec)
        elif app_type == AppType.DOCKER:
            self._add_docker_steps(steps, spec)
        elif app_type == AppType.STATIC:
            self._add_static_steps(steps, spec)
        elif app_type == AppType.SERVERLESS:
            self._add_serverless_steps(steps, spec)
        elif app_type == AppType.GO:
            self._add_go_steps(steps, spec)
        elif app_type == AppType.RUST:
            self._add_rust_steps(steps, spec)
        elif app_type == AppType.PHP:
            self._add_php_steps(steps, spec)
        elif app_type == AppType.RUBY:
            self._add_ruby_steps(steps, spec)
        elif app_type == AppType.DOTNET:
            self._add_dotnet_steps(steps, spec)
        
        return yaml.dump(workflow, default_flow_style=False, sort_keys=False)
    
    def _add_nodejs_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Node.js specific build and deploy steps."""
        # Setup Node.js
        steps.append({
            'name': 'Setup Node.js',
            'uses': 'actions/setup-node@v3',
            'with': {
                'node-version': spec.intent.configuration.get('node_version', '18')
            }
        })
        
        # Install dependencies
        steps.append({
            'name': 'Install dependencies',
            'run': 'npm ci'
        })
        
        # Run tests
        steps.append({
            'name': 'Run tests',
            'run': 'npm test'
        })
        
        # Build application
        steps.append({
            'name': 'Build application',
            'run': 'npm run build'
        })
        
        # Deploy to AWS (example: S3 + CloudFront or ECS)
        if 's3' in spec.intent.target_services:
            steps.append({
                'name': 'Deploy to S3',
                'run': 'aws s3 sync ./build s3://${{ secrets.S3_BUCKET_NAME }} --delete'
            })
        
        if 'ecs' in spec.intent.target_services:
            steps.append({
                'name': 'Build and push Docker image',
                'run': '''
                    docker build -t ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }} .
                    docker push ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }}
                '''
            })
            steps.append({
                'name': 'Deploy to ECS',
                'run': 'aws ecs update-service --cluster ${{ secrets.ECS_CLUSTER }} --service ${{ secrets.ECS_SERVICE }} --force-new-deployment'
            })
    
    def _add_python_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Python specific build and deploy steps."""
        # Setup Python
        steps.append({
            'name': 'Setup Python',
            'uses': 'actions/setup-python@v4',
            'with': {
                'python-version': spec.intent.configuration.get('python_version', '3.11')
            }
        })
        
        # Install dependencies
        steps.append({
            'name': 'Install dependencies',
            'run': '''
                python -m pip install --upgrade pip
                pip install -r requirements.txt
            '''
        })
        
        # Run tests
        steps.append({
            'name': 'Run tests',
            'run': 'pytest'
        })
        
        # Deploy based on target services
        if 'lambda' in spec.intent.target_services:
            steps.append({
                'name': 'Package Lambda function',
                'run': 'zip -r function.zip .'
            })
            steps.append({
                'name': 'Deploy to Lambda',
                'run': 'aws lambda update-function-code --function-name ${{ secrets.LAMBDA_FUNCTION_NAME }} --zip-file fileb://function.zip'
            })
        
        if 'ecs' in spec.intent.target_services:
            steps.append({
                'name': 'Build and push Docker image',
                'run': '''
                    docker build -t ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }} .
                    docker push ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }}
                '''
            })
    
    def _add_java_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Java specific build and deploy steps."""
        # Setup Java
        steps.append({
            'name': 'Setup Java',
            'uses': 'actions/setup-java@v3',
            'with': {
                'java-version': spec.intent.configuration.get('java_version', '17'),
                'distribution': 'temurin'
            }
        })
        
        # Build with Maven or Gradle
        build_tool = spec.intent.configuration.get('build_tool', 'maven')
        if build_tool == 'maven':
            steps.append({
                'name': 'Build with Maven',
                'run': 'mvn clean package'
            })
        else:
            steps.append({
                'name': 'Build with Gradle',
                'run': './gradlew build'
            })
        
        # Deploy to ECS or Elastic Beanstalk
        if 'ecs' in spec.intent.target_services:
            steps.append({
                'name': 'Build and push Docker image',
                'run': '''
                    docker build -t ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }} .
                    docker push ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }}
                '''
            })
    
    def _add_docker_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Docker specific build and deploy steps."""
        # Login to ECR
        steps.append({
            'name': 'Login to Amazon ECR',
            'uses': 'aws-actions/amazon-ecr-login@v1'
        })
        
        # Build and push Docker image
        steps.append({
            'name': 'Build and push Docker image',
            'run': '''
                docker build -t ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }} .
                docker tag ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }} ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:latest
                docker push ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:${{ github.sha }}
                docker push ${{ secrets.ECR_REGISTRY }}/${{ secrets.ECR_REPOSITORY }}:latest
            '''
        })
        
        # Deploy to ECS
        if 'ecs' in spec.intent.target_services:
            steps.append({
                'name': 'Deploy to ECS',
                'run': 'aws ecs update-service --cluster ${{ secrets.ECS_CLUSTER }} --service ${{ secrets.ECS_SERVICE }} --force-new-deployment'
            })
    
    def _add_static_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add static website deployment steps."""
        # Deploy to S3
        steps.append({
            'name': 'Deploy to S3',
            'run': 'aws s3 sync . s3://${{ secrets.S3_BUCKET_NAME }} --delete --exclude ".git/*"'
        })
        
        # Invalidate CloudFront cache if configured
        if 'cloudfront' in spec.intent.target_services:
            steps.append({
                'name': 'Invalidate CloudFront cache',
                'run': 'aws cloudfront create-invalidation --distribution-id ${{ secrets.CLOUDFRONT_DISTRIBUTION_ID }} --paths "/*"'
            })
    
    def _add_serverless_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add serverless (Lambda) deployment steps."""
        # Setup runtime based on configuration
        runtime = spec.intent.configuration.get('runtime', 'python3.11')
        
        if runtime.startswith('python'):
            steps.append({
                'name': 'Setup Python',
                'uses': 'actions/setup-python@v4',
                'with': {
                    'python-version': runtime.replace('python', '')
                }
            })
            steps.append({
                'name': 'Install dependencies',
                'run': 'pip install -r requirements.txt -t .'
            })
        elif runtime.startswith('nodejs'):
            steps.append({
                'name': 'Setup Node.js',
                'uses': 'actions/setup-node@v3',
                'with': {
                    'node-version': runtime.replace('nodejs', '')
                }
            })
            steps.append({
                'name': 'Install dependencies',
                'run': 'npm ci'
            })
        
        # Package and deploy Lambda
        steps.append({
            'name': 'Package Lambda function',
            'run': 'zip -r function.zip .'
        })
        steps.append({
            'name': 'Deploy to Lambda',
            'run': 'aws lambda update-function-code --function-name ${{ secrets.LAMBDA_FUNCTION_NAME }} --zip-file fileb://function.zip'
        })
    
    async def generate_dockerfile(
        self, 
        spec: DeploymentSpecification
    ) -> str:
        """
        Generate Dockerfile for containerized applications.
        
        Args:
            spec: Deployment specification
            
        Returns:
            Dockerfile content as string
        """
        app_type = spec.intent.app_type
        
        if app_type == AppType.NODEJS:
            return self._generate_nodejs_dockerfile(spec)
        elif app_type == AppType.PYTHON:
            return self._generate_python_dockerfile(spec)
        elif app_type == AppType.JAVA:
            return self._generate_java_dockerfile(spec)
        else:
            raise ValueError(f"Dockerfile generation not supported for app type: {app_type.value}")
    
    def _generate_nodejs_dockerfile(
        self,
        spec: DeploymentSpecification
    ) -> str:
        """Generate Dockerfile for Node.js applications."""
        node_version = spec.intent.configuration.get('node_version', '18')
        port = spec.intent.configuration.get('port', 3000)
        
        return f"""# Node.js Dockerfile
FROM node:{node_version}-alpine

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci --only=production

# Copy application code
COPY . .

# Build application if needed
RUN if [ -f "package.json" ] && grep -q "\\"build\\"" package.json; then npm run build; fi

# Expose port
EXPOSE {port}

# Set environment to production
ENV NODE_ENV=production

# Start application
CMD ["npm", "start"]
"""
    
    def _generate_python_dockerfile(
        self,
        spec: DeploymentSpecification
    ) -> str:
        """Generate Dockerfile for Python applications."""
        python_version = spec.intent.configuration.get('python_version', '3.11')
        port = spec.intent.configuration.get('port', 8000)
        
        return f"""# Python Dockerfile
FROM python:{python_version}-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \\
    gcc \\
    && rm -rf /var/lib/apt/lists/*

# Copy requirements file
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE {port}

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Start application (adjust command based on framework)
CMD ["python", "app.py"]
"""
    
    def _generate_java_dockerfile(
        self,
        spec: DeploymentSpecification
    ) -> str:
        """Generate Dockerfile for Java applications."""
        java_version = spec.intent.configuration.get('java_version', '17')
        port = spec.intent.configuration.get('port', 8080)
        build_tool = spec.intent.configuration.get('build_tool', 'maven')
        
        if build_tool == 'maven':
            return f"""# Java Maven Dockerfile
FROM maven:3.8-openjdk-{java_version} AS build

# Set working directory
WORKDIR /app

# Copy pom.xml and download dependencies
COPY pom.xml .
RUN mvn dependency:go-offline

# Copy source code and build
COPY src ./src
RUN mvn clean package -DskipTests

# Runtime stage
FROM openjdk:{java_version}-jre-slim

WORKDIR /app

# Copy JAR from build stage
COPY --from=build /app/target/*.jar app.jar

# Expose port
EXPOSE {port}

# Run application
ENTRYPOINT ["java", "-jar", "app.jar"]
"""
        else:
            return f"""# Java Gradle Dockerfile
FROM gradle:7.6-jdk{java_version} AS build

# Set working directory
WORKDIR /app

# Copy gradle files
COPY build.gradle settings.gradle ./
COPY gradle ./gradle

# Download dependencies
RUN gradle dependencies --no-daemon

# Copy source code and build
COPY src ./src
RUN gradle build -x test --no-daemon

# Runtime stage
FROM openjdk:{java_version}-jre-slim

WORKDIR /app

# Copy JAR from build stage
COPY --from=build /app/build/libs/*.jar app.jar

# Expose port
EXPOSE {port}

# Run application
ENTRYPOINT ["java", "-jar", "app.jar"]
"""
    
    def validate_workflow_yaml(self, yaml_content: str) -> bool:
        """
        Validate GitHub Actions workflow YAML syntax.
        
        Args:
            yaml_content: YAML content to validate
            
        Returns:
            True if valid, False otherwise
        """
        try:
            workflow = yaml.safe_load(yaml_content)
            
            # Handle None or non-dict results
            if not isinstance(workflow, dict):
                return False
            
            # Check required fields
            if 'name' not in workflow:
                return False
            # 'on' can be parsed as boolean True by YAML parser
            if 'on' not in workflow and True not in workflow:
                return False
            if 'jobs' not in workflow:
                return False
            
            # Validate jobs structure
            for job_name, job_config in workflow['jobs'].items():
                if not isinstance(job_config, dict):
                    return False
                if 'runs-on' not in job_config:
                    return False
                if 'steps' not in job_config:
                    return False
                
                # Validate steps
                for step in job_config['steps']:
                    if not isinstance(step, dict):
                        return False
                    # Each step must have either 'uses' or 'run'
                    if 'uses' not in step and 'run' not in step:
                        return False
            
            return True
        except (yaml.YAMLError, AttributeError, TypeError):
            return False

    def _add_go_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Go specific build and deploy steps."""
        steps.append({
            'name': 'Setup Go',
            'uses': 'actions/setup-go@v4',
            'with': {'go-version': '1.21'}
        })
        steps.append({'name': 'Build Go binary', 'run': 'go build -o app .'})
        steps.append({'name': 'Deploy to AWS', 'run': 'echo "Deploy Go app via ECS/Fargate"'})

    def _add_rust_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Rust specific build and deploy steps."""
        steps.append({
            'name': 'Setup Rust',
            'uses': 'dtolnay/rust-toolchain@stable'
        })
        steps.append({'name': 'Build Rust binary', 'run': 'cargo build --release'})
        steps.append({'name': 'Deploy to AWS', 'run': 'echo "Deploy Rust app via ECS/Fargate"'})

    def _add_php_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add PHP/Laravel specific build and deploy steps."""
        steps.append({
            'name': 'Setup PHP',
            'uses': 'shivammathur/setup-php@v2',
            'with': {'php-version': '8.2'}
        })
        steps.append({'name': 'Install Composer dependencies', 'run': 'composer install --no-dev --optimize-autoloader'})
        steps.append({'name': 'Deploy to AWS', 'run': 'echo "Deploy PHP app via ECS/Fargate"'})

    def _add_ruby_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add Ruby/Rails specific build and deploy steps."""
        steps.append({
            'name': 'Setup Ruby',
            'uses': 'ruby/setup-ruby@v1',
            'with': {'ruby-version': '3.2'}
        })
        steps.append({'name': 'Install dependencies', 'run': 'bundle install'})
        steps.append({'name': 'Deploy to AWS', 'run': 'echo "Deploy Ruby app via ECS/Fargate"'})

    def _add_dotnet_steps(
        self,
        steps: list,
        spec: DeploymentSpecification
    ) -> None:
        """Add .NET specific build and deploy steps."""
        steps.append({
            'name': 'Setup .NET',
            'uses': 'actions/setup-dotnet@v3',
            'with': {'dotnet-version': '8.0.x'}
        })
        steps.append({'name': 'Build .NET project', 'run': 'dotnet build --configuration Release'})
        steps.append({'name': 'Publish .NET project', 'run': 'dotnet publish --configuration Release --output ./publish'})
        steps.append({'name': 'Deploy to AWS', 'run': 'echo "Deploy .NET app via ECS/Fargate"'})
