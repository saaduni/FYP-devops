"""
Analysis Migration Service - Phase 5

Handles migration from v1.0 to v2.0 analysis schema.
Supports both versions simultaneously during transition.
"""

from typing import Dict, Optional
from datetime import datetime
from core.database.firebase import initialize_store


class AnalysisMigrationService:
    """Service for managing analysis schema migration."""
    
    @staticmethod
    def get_analysis_version(app_id: str) -> str:
        """
        Get the analysis version for an application.
        
        Args:
            app_id: Application ID
            
        Returns:
            "1.0", "2.0", or "none"
        """
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            return "none"
        
        app_data = app_doc.to_dict()
        return app_data.get('codeAnalysisVersion', '1.0')
    
    @staticmethod
    def get_analysis(app_id: str) -> Optional[Dict]:
        """
        Get code analysis for an application (any version).
        
        Args:
            app_id: Application ID
            
        Returns:
            Analysis dict or None
        """
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            return None
        
        app_data = app_doc.to_dict()
        return app_data.get('codeAnalysis')
    
    @staticmethod
    def needs_migration(app_id: str) -> bool:
        """
        Check if an application needs migration to v2.0.
        
        Args:
            app_id: Application ID
            
        Returns:
            True if migration needed
        """
        version = AnalysisMigrationService.get_analysis_version(app_id)
        return version == "1.0"
    
    @staticmethod
    async def migrate_to_v2(app_id: str, force: bool = False) -> Dict:
        """
        Migrate an application from v1.0 to v2.0 analysis.
        
        Args:
            app_id: Application ID
            force: Force re-analysis even if v2.0 exists
            
        Returns:
            Migration result dict
        """
        from core.services.repo_analysis_service import RepoAnalysisService
        
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            return {
                'success': False,
                'error': 'Application not found'
            }
        
        app_data = app_doc.to_dict()
        current_version = app_data.get('codeAnalysisVersion', '1.0')
        
        # Skip if already v2.0 and not forcing
        if current_version == '2.0' and not force:
            return {
                'success': True,
                'message': 'Already using v2.0 analysis',
                'version': '2.0'
            }
        
        # Get repository info
        source_repo = app_data.get('sourceRepo')
        if not source_repo:
            return {
                'success': False,
                'error': 'No source repository found'
            }
        
        owner = source_repo.get('owner')
        repo = source_repo.get('repo')
        branch = source_repo.get('branch', 'main')
        
        if not owner or not repo:
            return {
                'success': False,
                'error': 'Invalid repository information'
            }
        
        # Trigger v2.0 analysis
        try:
            repo_url = f"https://github.com/{owner}/{repo}.git"
            
            # Get GitHub token if available
            github_token = app_data.get('githubToken')
            
            analysis_service = RepoAnalysisService()
            analysis = await analysis_service.analyze_repository(
                app_id=app_id,
                repo_url=repo_url,
                branch=branch,
                github_token=github_token
            )
            
            return {
                'success': True,
                'message': 'Successfully migrated to v2.0',
                'version': '2.0',
                'analysis': analysis
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': f'Migration failed: {str(e)}'
            }
    
    @staticmethod
    async def migrate_all_applications(batch_size: int = 10) -> Dict:
        """
        Migrate all applications with v1.0 analysis to v2.0.
        
        Args:
            batch_size: Number of apps to migrate in parallel
            
        Returns:
            Migration summary dict
        """
        import asyncio
        
        db = initialize_store()
        
        # Find all apps with v1.0 analysis
        apps_query = db.collection('applications').where(
            'codeAnalysisVersion', '==', '1.0'
        ).stream()
        
        apps_to_migrate = []
        for app_doc in apps_query:
            app_data = app_doc.to_dict()
            if app_data.get('sourceRepo'):  # Only migrate apps with repos
                apps_to_migrate.append(app_doc.id)
        
        total = len(apps_to_migrate)
        print(f"Found {total} applications to migrate")
        
        if total == 0:
            return {
                'success': True,
                'message': 'No applications need migration',
                'total': 0,
                'migrated': 0,
                'failed': 0
            }
        
        # Migrate in batches
        migrated = 0
        failed = 0
        errors = []
        
        for i in range(0, total, batch_size):
            batch = apps_to_migrate[i:i + batch_size]
            
            print(f"Migrating batch {i // batch_size + 1} ({len(batch)} apps)...")
            
            # Migrate batch in parallel
            tasks = [
                AnalysisMigrationService.migrate_to_v2(app_id)
                for app_id in batch
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for app_id, result in zip(batch, results):
                if isinstance(result, Exception):
                    failed += 1
                    errors.append({
                        'app_id': app_id,
                        'error': str(result)
                    })
                elif result.get('success'):
                    migrated += 1
                else:
                    failed += 1
                    errors.append({
                        'app_id': app_id,
                        'error': result.get('error', 'Unknown error')
                    })
            
            # Small delay between batches
            if i + batch_size < total:
                await asyncio.sleep(2)
        
        return {
            'success': True,
            'message': f'Migration complete: {migrated} succeeded, {failed} failed',
            'total': total,
            'migrated': migrated,
            'failed': failed,
            'errors': errors if errors else None
        }
    
    @staticmethod
    def get_migration_stats() -> Dict:
        """
        Get migration statistics across all applications.
        
        Returns:
            Stats dict with version counts
        """
        db = initialize_store()
        
        # Count v1.0 apps
        v1_count = len(list(db.collection('applications').where(
            'codeAnalysisVersion', '==', '1.0'
        ).stream()))
        
        # Count v2.0 apps
        v2_count = len(list(db.collection('applications').where(
            'codeAnalysisVersion', '==', '2.0'
        ).stream()))
        
        # Count apps without analysis
        all_apps = len(list(db.collection('applications').stream()))
        no_analysis = all_apps - v1_count - v2_count
        
        return {
            'total_applications': all_apps,
            'v1_analysis': v1_count,
            'v2_analysis': v2_count,
            'no_analysis': no_analysis,
            'migration_progress': round((v2_count / all_apps * 100) if all_apps > 0 else 0, 2)
        }
    
    @staticmethod
    def convert_v1_to_v2_format(v1_analysis: Dict) -> Dict:
        """
        Convert v1.0 analysis to v2.0 format (best effort).
        
        This is a compatibility layer for displaying v1.0 data in v2.0 UI.
        Not a replacement for proper v2.0 analysis.
        
        Args:
            v1_analysis: v1.0 analysis dict
            
        Returns:
            v2.0-compatible analysis dict
        """
        # Determine if deployable
        framework = v1_analysis.get('framework')
        is_deployable = bool(framework and framework != 'Unknown')
        
        # Create single component from v1.0 data
        component = {
            'id': 'main',
            'name': v1_analysis.get('framework', 'Application'),
            'framework': v1_analysis.get('framework', 'Unknown'),
            'path': '/',
            'buildCommand': v1_analysis.get('buildCommand'),
            'startCommand': v1_analysis.get('startCommand'),
            'port': v1_analysis.get('ports', [3000])[0] if v1_analysis.get('ports') else 3000,
            'hasApi': v1_analysis.get('apiRoutes', False),
            'hasDatabase': bool(v1_analysis.get('database')),
            'description': f"{v1_analysis.get('framework', 'Unknown')} application"
        }
        
        return {
            'isDeployable': is_deployable,
            'requiresUserChoice': False,  # v1.0 never has multiple components
            'deployableComponents': [component] if is_deployable else [],
            'nonDeployableReason': 'unknown' if not is_deployable else None,
            'detectedFrameworks': [v1_analysis.get('framework')] if v1_analysis.get('framework') else [],
            'hasMonorepo': False,
            'analysisVersion': '1.0',
            'convertedFrom': 'v1.0',
            # Preserve original v1.0 data
            'v1_data': v1_analysis
        }
