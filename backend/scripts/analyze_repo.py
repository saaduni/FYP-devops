#!/usr/bin/env python3
"""
Deep Repository Analysis Script (v2.0)

Runs inside AWS CodeBuild to analyze a cloned repository.
Detects frameworks, build configs, and deployment requirements.
"""

import os
import json
import sys
import argparse
from pathlib import Path
from typing import Dict, List, Optional


class RepoAnalyzer:
    """Analyzes repository structure and detects deployable components."""
    
    def __init__(self, repo_path: str, component_path: Optional[str] = None):
        self.repo_path = Path(repo_path)
        if component_path:
            self.repo_path = self.repo_path / component_path
        self.components = []
        
    def analyze(self) -> Dict:
        """Run full repository analysis."""
        
        print(f"Analyzing repository at: {self.repo_path}")
        
        # Detect all potential components
        self.detect_components()
        
        # Determine if deployable
        is_deployable = len(self.components) > 0
        requires_choice = len(self.components) > 1
        
        result = {
            "version": "2.0",
            "isDeployable": is_deployable,
            "requiresUserChoice": requires_choice,
            "components": self.components,
            "detectedStructure": self.detect_structure_type(),
            "rootFiles": self.list_root_files()
        }
        
        print(f"\nAnalysis complete:")
        print(f"  Deployable: {is_deployable}")
        print(f"  Requires choice: {requires_choice}")
        print(f"  Components found: {len(self.components)}")
        
        return result
    
    def detect_structure_type(self) -> str:
        """Detect repository structure type."""
        
        # Check for monorepo indicators
        common_folders = ['client', 'server', 'frontend', 'backend', 'api', 'web', 'app', 'packages', 'apps']
        found_folders = []
        
        for folder in common_folders:
            folder_path = self.repo_path / folder
            if folder_path.is_dir():
                found_folders.append(folder)
        
        if len(found_folders) >= 2:
            return "monorepo"
        elif len(found_folders) == 1:
            return "single-folder"
        else:
            return "single-root"
    
    def list_root_files(self) -> List[str]:
        """List files in root directory."""
        try:
            return [f.name for f in self.repo_path.iterdir() if f.is_file()]
        except:
            return []
    
    def detect_components(self):
        """Detect all deployable components in the repository."""
        
        # Check root directory
        root_component = self.analyze_directory(self.repo_path, "root", "/")
        if root_component:
            self.components.append(root_component)
        
        # Check common monorepo folders
        monorepo_folders = [
            ('client', 'Client'),
            ('frontend', 'Frontend'),
            ('web', 'Web'),
            ('app', 'App'),
            ('server', 'Server'),
            ('backend', 'Backend'),
            ('api', 'API'),
            ('packages', None),  # Will scan subdirectories
            ('apps', None)  # Will scan subdirectories
        ]
        
        for folder_name, display_name in monorepo_folders:
            folder_path = self.repo_path / folder_name
            
            if folder_path.is_dir():
                if display_name:
                    # Single component folder
                    component = self.analyze_directory(folder_path, display_name, f"/{folder_name}")
                    if component:
                        self.components.append(component)
                else:
                    # Scan subdirectories (for packages/apps)
                    for subdir in folder_path.iterdir():
                        if subdir.is_dir():
                            component = self.analyze_directory(
                                subdir,
                                subdir.name.title(),
                                f"/{folder_name}/{subdir.name}"
                            )
                            if component:
                                self.components.append(component)
    
    def _detect_nextjs_static_export(self, path: Path) -> bool:
        """Check if a Next.js project has output: 'export' configured."""
        import re
        config_files = ['next.config.js', 'next.config.mjs', 'next.config.ts', 'next.config.cjs']
        for cf in config_files:
            cfg_path = path / cf
            if cfg_path.is_file():
                try:
                    content = cfg_path.read_text(encoding='utf-8', errors='ignore')
                    if re.search(r"output\s*:\s*['\"]export['\"]", content):
                        return True
                except:
                    pass
        return False

    def analyze_directory(self, path: Path, name: str, relative_path: str) -> Optional[Dict]:
        """Analyze a single directory for deployable components."""
        
        # Detect framework and type
        framework_info = self.detect_framework(path)
        
        if not framework_info:
            return None
        
        has_database = self.detect_database(path)
        
        # Determine recommended deployment
        rec_type = "ecs_app"
        if framework_info['type'] == 'frontend':
            if framework_info['framework'] in ("Next.js", "Nuxt.js", "SvelteKit", "Remix"):
                if framework_info['framework'] == 'Next.js' and self._detect_nextjs_static_export(path):
                    rec_type = "static_site"
                else:
                    rec_type = "ecs_app"
            else:
                rec_type = "static_site"
        elif framework_info['type'] in ('backend', 'fullstack'):
            rec_type = "ecs_with_db" if has_database else "ecs_app"

        component = {
            "id": relative_path.replace('/', '_').strip('_'),
            "name": name,
            "path": relative_path,
            "framework": framework_info['framework'],
            "type": framework_info['type'],
            "language": framework_info['language'],
            "buildCommand": framework_info.get('buildCommand'),
            "startCommand": framework_info.get('startCommand'),
            "port": framework_info.get('port', 3000),
            "hasDatabase": has_database,
            "environmentVariables": self.detect_env_vars(path),
            "recommendedDeployment": rec_type,
            "recommendedDeploymentType": rec_type
        }
        
        return component
    
    def detect_framework(self, path: Path) -> Optional[Dict]:
        """Detect framework and build configuration."""
        
        # Node.js / JavaScript / TypeScript
        package_json = path / 'package.json'
        if package_json.exists():
            return self.analyze_nodejs(path, package_json)
        
        # Python
        requirements_txt = path / 'requirements.txt'
        pyproject_toml = path / 'pyproject.toml'
        setup_py = path / 'setup.py'
        
        if requirements_txt.exists() or pyproject_toml.exists() or setup_py.exists():
            return self.analyze_python(path)
        
        # Go
        go_mod = path / 'go.mod'
        if go_mod.exists():
            return self.analyze_go(path)
        
        # Java / Maven
        pom_xml = path / 'pom.xml'
        if pom_xml.exists():
            return self.analyze_java_maven(path)
        
        # Java / Gradle
        build_gradle = path / 'build.gradle'
        if build_gradle.exists():
            return self.analyze_java_gradle(path)
        
        # Ruby
        gemfile = path / 'Gemfile'
        if gemfile.exists():
            return self.analyze_ruby(path)
        
        # PHP
        composer_json = path / 'composer.json'
        if composer_json.exists():
            return self.analyze_php(path)
        
        # Static HTML
        index_html = path / 'index.html'
        if index_html.exists():
            return {
                'framework': 'Static HTML',
                'type': 'frontend',
                'language': 'html',
                'buildCommand': None,
                'startCommand': None,
                'port': 80
            }
        
        return None
    
    def analyze_nodejs(self, path: Path, package_json_path: Path) -> Dict:
        """Analyze Node.js project."""
        
        try:
            with open(package_json_path, 'r', encoding='utf-8') as f:
                package_data = json.load(f)
        except:
            package_data = {}
        
        dependencies = package_data.get('dependencies', {})
        dev_dependencies = package_data.get('devDependencies', {})
        scripts = package_data.get('scripts', {})
        
        # Detect framework
        framework = 'Node.js'
        app_type = 'backend'
        
        if 'next' in dependencies:
            framework = 'Next.js'
            if self._detect_nextjs_static_export(path):
                app_type = 'frontend'
            else:
                app_type = 'fullstack'
        elif 'react' in dependencies or 'react-dom' in dependencies:
            framework = 'React'
            app_type = 'frontend'
        elif 'vue' in dependencies:
            framework = 'Vue.js'
            app_type = 'frontend'
        elif 'angular' in dependencies or '@angular/core' in dependencies:
            framework = 'Angular'
            app_type = 'frontend'
        elif 'express' in dependencies:
            framework = 'Express.js'
            app_type = 'backend'
        elif 'fastify' in dependencies:
            framework = 'Fastify'
            app_type = 'backend'
        elif 'koa' in dependencies:
            framework = 'Koa'
            app_type = 'backend'
        elif 'nestjs' in dependencies or '@nestjs/core' in dependencies:
            framework = 'NestJS'
            app_type = 'backend'
        
        # Detect build and start commands
        build_cmd = scripts.get('build')
        start_cmd = scripts.get('start') or scripts.get('serve')
        
        # Default port detection
        port = 3000
        if app_type == 'backend':
            port = 8080
        
        return {
            'framework': framework,
            'type': app_type,
            'language': 'javascript',
            'buildCommand': build_cmd,
            'startCommand': start_cmd,
            'port': port
        }
    
    def analyze_python(self, path: Path) -> Dict:
        """Analyze Python project."""
        
        framework = 'Python'
        app_type = 'backend'
        
        # Check for common Python frameworks
        requirements = path / 'requirements.txt'
        if requirements.exists():
            try:
                with open(requirements, 'r', encoding='utf-8') as f:
                    content = f.read().lower()
                    
                    if 'django' in content:
                        framework = 'Django'
                    elif 'flask' in content:
                        framework = 'Flask'
                    elif 'fastapi' in content:
                        framework = 'FastAPI'
                    elif 'streamlit' in content:
                        framework = 'Streamlit'
                        app_type = 'frontend'
            except:
                pass
        
        return {
            'framework': framework,
            'type': app_type,
            'language': 'python',
            'buildCommand': 'pip install -r requirements.txt',
            'startCommand': None,
            'port': 8000
        }
    
    def analyze_go(self, path: Path) -> Dict:
        """Analyze Go project."""
        
        return {
            'framework': 'Go',
            'type': 'backend',
            'language': 'go',
            'buildCommand': 'go build',
            'startCommand': None,
            'port': 8080
        }
    
    def analyze_java_maven(self, path: Path) -> Dict:
        """Analyze Java Maven project."""
        
        return {
            'framework': 'Java (Maven)',
            'type': 'backend',
            'language': 'java',
            'buildCommand': 'mvn clean package',
            'startCommand': None,
            'port': 8080
        }
    
    def analyze_java_gradle(self, path: Path) -> Dict:
        """Analyze Java Gradle project."""
        
        return {
            'framework': 'Java (Gradle)',
            'type': 'backend',
            'language': 'java',
            'buildCommand': './gradlew build',
            'startCommand': None,
            'port': 8080
        }
    
    def analyze_ruby(self, path: Path) -> Dict:
        """Analyze Ruby project."""
        
        framework = 'Ruby'
        
        # Check for Rails
        if (path / 'config' / 'application.rb').exists():
            framework = 'Ruby on Rails'
        
        return {
            'framework': framework,
            'type': 'backend',
            'language': 'ruby',
            'buildCommand': 'bundle install',
            'startCommand': None,
            'port': 3000
        }
    
    def analyze_php(self, path: Path) -> Dict:
        """Analyze PHP project."""
        
        framework = 'PHP'
        
        # Check for Laravel
        if (path / 'artisan').exists():
            framework = 'Laravel'
        
        return {
            'framework': framework,
            'type': 'backend',
            'language': 'php',
            'buildCommand': 'composer install',
            'startCommand': None,
            'port': 8000
        }
    
    def detect_database(self, path: Path) -> bool:
        """Detect if project uses a database."""
        
        # Check for database config files
        db_indicators = [
            'prisma/schema.prisma',
            'database.yml',
            'knexfile.js',
            'ormconfig.json',
            'sequelize.config.js'
        ]
        
        for indicator in db_indicators:
            if (path / indicator).exists():
                return True
        
        # Check package.json for database libraries
        package_json = path / 'package.json'
        if package_json.exists():
            try:
                with open(package_json, 'r', encoding='utf-8') as f:
                    content = f.read().lower()
                    db_libs = ['prisma', 'mongoose', 'sequelize', 'typeorm', 'knex', 'pg', 'mysql', 'mongodb']
                    if any(lib in content for lib in db_libs):
                        return True
            except:
                pass
        
        # Check requirements.txt for database libraries
        requirements = path / 'requirements.txt'
        if requirements.exists():
            try:
                with open(requirements, 'r', encoding='utf-8') as f:
                    content = f.read().lower()
                    db_libs = ['psycopg2', 'pymongo', 'sqlalchemy', 'django-db', 'mysql-connector']
                    if any(lib in content for lib in db_libs):
                        return True
            except:
                pass
        
        return False
    
    def detect_env_vars(self, path: Path) -> List[str]:
        """Detect required environment variables."""
        # NOTE: env var detection disabled — user manages env vars manually
        return []


def main():
    """Main entry point."""
    
    parser = argparse.ArgumentParser(description='Analyze repository for deployment')
    parser.add_argument('--repo-path', required=True, help='Path to repository')
    parser.add_argument('--output', required=True, help='Output JSON file')
    parser.add_argument('--app-id', required=True, help='Application ID')
    parser.add_argument('--component-path', default=None, help='Specific component path to analyze')
    
    args = parser.parse_args()
    
    print(f"Starting analysis...")
    print(f"  Repo path: {args.repo_path}")
    if args.component_path:
        print(f"  Component path: {args.component_path}")
    print(f"  App ID: {args.app_id}")
    print(f"  Output: {args.output}")
    
    # Run analysis
    analyzer = RepoAnalyzer(args.repo_path, args.component_path)
    result = analyzer.analyze()
    
    # Add metadata
    result['appId'] = args.app_id
    result['analyzedAt'] = None  # Will be set by backend
    
    # Write output
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    
    print(f"\nResults written to: {args.output}")
    print(f"Analysis successful!")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
