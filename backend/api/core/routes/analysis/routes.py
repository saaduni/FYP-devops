"""
Repository Analysis API Routes

Endpoints for triggering and checking repository analysis.
"""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from typing import Optional
from core.services.repo_analysis_service import RepoAnalysisService
from core.services.ai_prompt_builder import AIPromptBuilder
from core.database.firebase import initialize_store


analysis_router = APIRouter()
analysis_service = RepoAnalysisService()


class AnalyzeRequest(BaseModel):
    """Request to analyze a repository."""
    app_id: str
    repo_url: str
    branch: str = 'main'
    force: bool = False  # Force re-analysis even if already analyzed


@analysis_router.post("/applications/{app_id}/analyze")
async def trigger_analysis(app_id: str, request: Request):
    """
    Trigger repository analysis for an application.
    
    Analysis priority:
    1. AI-powered analysis (v3.0) — fast, uses LLM via OpenRouter
    2. Deep analysis via CodeBuild (v2.0) — clones repo, runs scripts
    3. Rule-based analysis (v1.0) — regex/keyword fallback
    
    Args:
        app_id: Application ID
        
    Returns:
        Analysis status and result
    """
    try:
        # Get application from Firestore
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )
        
        app_data = app_doc.to_dict()
        
        # Check if already analyzing
        if app_data.get('analysis_status') == 'IN_PROGRESS':
            return {
                'status': 'IN_PROGRESS',
                'message': 'Analysis already in progress',
                'build_id': app_data.get('analysis_build_id')
            }
        
        # Get repository info
        repo_url = app_data.get('repositoryUrl')
        branch = app_data.get('branch', 'main')
        
        if not repo_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Repository URL not found"
            )
        
        # Get GitHub token from user
        user_id = app_data.get('userId')
        user_doc = db.collection('users').document(user_id).get()
        github_token = None
        
        if user_doc.exists:
            user_data = user_doc.to_dict()
            github_token = user_data.get('github_access_token')
        
        # Extract owner/repo from URL
        parts = repo_url.rstrip('/').split('/')
        owner = parts[-2]
        repo = parts[-1].replace('.git', '')
        
        print(f"→ Triggering analysis for {app_id}")
        print(f"  Repository: {repo_url}")
        print(f"  Branch: {branch}")
        
        # Mark as in progress
        db.collection('applications').document(app_id).update({
            'analysis_status': 'IN_PROGRESS',
        })
        
        # PHASE 1: Quick Structure Analysis (AI-based, no CodeBuild)
        # Detect if monorepo and identify components
        try:
            from core.services.structure_analyzer import StructureAnalyzer
            from core.services.github_service import GitHubService
            
            print("📋 Phase 1: Analyzing repository structure...")
            
            github_service = GitHubService(github_token)
            structure_analyzer = StructureAnalyzer(github_service)
            
            structure_result = await structure_analyzer.analyze_structure(
                owner=owner,
                repo=repo,
                branch=branch
            )
            
            is_monorepo = structure_result.get('isMonorepo', False)
            components = structure_result.get('standaloneApps', [])  # Map standaloneApps to components
            
            print(f"✓ Structure analysis complete:")
            print(f"  - Is monorepo: {is_monorepo}")
            print(f"  - Components found: {len(components)}")
            
            if is_monorepo and len(components) > 1:
                # Monorepo detected - store structure and wait for user selection
                print(f"✓ Monorepo detected - user must select component before deep analysis")
                
                # Convert standaloneApps format to deployableComponents format
                # CRITICAL: Use path as ID for stable lookups across analysis runs
                deployable_components = [
                    {
                        "id": (app.get('path') or app.get('id', '')).strip().rstrip('/') or app.get('id'),
                        "name": app.get('name'),
                        "path": app.get('path'),
                        "type": app.get('type'),
                        "framework": app.get('framework'),
                        "confidence": app.get('confidence', 'medium'),
                        "files_to_read": app.get('files_to_read', [])
                    }
                    for app in components
                ]
                
                analysis_data = {
                    "analysisVersion": "3.0",
                    "isDeployable": True,
                    "requiresUserChoice": True,
                    "appType": "monorepo",
                    "deployableComponents": deployable_components,
                    "aiSummary": structure_result.get('reasoning', 'Multi-component repository detected'),
                    "detectedTechStack": "Multiple frameworks",
                    "framework": "Multiple frameworks",
                    "language": "Multiple languages",
                    "structureOnly": True,  # Flag indicating this is structure-only, not deep analysis
                }
                
                # Save structure analysis to Firestore
                from datetime import datetime
                db.collection('applications').document(app_id).update({
                    'codeAnalysis': analysis_data,
                    'codeAnalysisVersion': '3.0',
                    'analysis_status': 'STRUCTURE_COMPLETE',  # New status
                    'analysis_completed_at': datetime.utcnow().isoformat()
                })
                
                return {
                    'status': 'STRUCTURE_COMPLETE',
                    'message': 'Structure analysis complete - please select a component to continue',
                    'version': '3.0',
                    'result': analysis_data,
                    'requires_component_selection': True
                }
            
            # Single app or monorepo with only one component - proceed to Phase 2
            print(f"📋 Phase 2: Starting deep analysis...")
            
        except Exception as structure_error:
            print(f"⚠ Structure analysis failed: {str(structure_error)}")
            print("→ Falling back to full AI analysis...")
        
        # PHASE 2: Deep Analysis (AI-powered for full repo, or CodeBuild for selected component)
        # Try AI-powered analysis first (v3.0) — fast, no AWS needed
        try:
            from core.services.ai_code_analyzer import AICodeAnalyzer
            from core.services.github_service import GitHubService
            
            print("→ Running AI-powered deep analysis (v3.0)...")
            
            github_service = GitHubService(github_token)
            ai_analyzer = AICodeAnalyzer(github_service)
            
            result = await ai_analyzer.analyze_repository(
                owner=owner,
                repo=repo,
                branch=branch
            )
            
            # Store result in Firestore
            from datetime import datetime
            db.collection('applications').document(app_id).update({
                'codeAnalysis': result,
                'codeAnalysisVersion': '3.0',
                'analysis_status': 'COMPLETED',
                'analysis_completed_at': datetime.utcnow().isoformat()
            })
            
            return {
                'status': 'COMPLETED',
                'message': 'AI-powered analysis completed successfully',
                'version': '3.0',
                'result': result
            }
            
        except Exception as ai_error:
            print(f"✗ AI analysis failed: {str(ai_error)}")
            print("→ Falling back to CodeBuild/rule-based analysis...")
        
        # Fallback: Use the existing RepoAnalysisService (CodeBuild → v1.0)
        result = await analysis_service.analyze_repository(
            app_id=app_id,
            repo_url=repo_url,
            branch=branch,
            github_token=github_token
        )
        
        return {
            'status': 'COMPLETED',
            'message': 'Analysis completed successfully',
            'result': result
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Analysis failed: {str(e)}")
        
        # Reset status on failure
        try:
            db = initialize_store()
            db.collection('applications').document(app_id).update({
                'analysis_status': 'FAILED',
            })
        except Exception:
            pass
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}"
        )


@analysis_router.get("/applications/{app_id}/analysis/status")
async def get_analysis_status(app_id: str):
    """
    Get current analysis status for an application.
    
    Args:
        app_id: Application ID
        
    Returns:
        Analysis status and results
    """
    try:
        status_info = analysis_service.get_analysis_status(app_id)
        
        # Log the status for debugging
        print(f"→ Analysis status for {app_id}: {status_info.get('status')}")
        
        if status_info['status'] == 'NOT_FOUND':
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )
        
        return status_info
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting analysis status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get status: {str(e)}"
        )


@analysis_router.post("/applications/{app_id}/analyze-component")
async def analyze_component(app_id: str, component_id: Optional[str] = None):
    """
    Phase 2: Deep analysis of a selected component (for monorepos).
    
    This endpoint is called AFTER the user selects a component from the structure analysis.
    It triggers CodeBuild to analyze only the selected component's directory.
    
    Args:
        app_id: Application ID
        component_id: Component ID to analyze (e.g., 'client-nextjs', 'server-express')
        
    Returns:
        Analysis result for the selected component
    """
    try:
        from core.database.firebase import initialize_store
        
        # Validate component_id is provided
        if not component_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="component_id query parameter is required"
            )
        
        db = initialize_store()
        app_ref = db.collection('applications').document(app_id)
        app_doc = app_ref.get()
        
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )
        
        app_data = app_doc.to_dict()
        
        # Get existing structure analysis
        code_analysis = app_data.get('codeAnalysis', {})
        
        # Check if structure analysis exists
        if not code_analysis:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No analysis found. Run initial analysis first."
            )
        
        # Check if this is a structure-only analysis (monorepo)
        if not code_analysis.get('structureOnly') and not code_analysis.get('requiresUserChoice'):
            # Already has full analysis, just return it
            print(f"→ Full analysis already exists for {app_id}")
            return {
                'status': 'COMPLETED',
                'message': 'Analysis already complete',
                'component_id': component_id,
                'result': code_analysis
            }
        
        # Find the selected component
        components = code_analysis.get('deployableComponents', [])
        
        if not components:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No deployable components found in analysis"
            )
        
        component = next((c for c in components if c.get('id') == component_id), None)
        if not component:
            # Accept path/name matches to avoid brittle ID-only lookups.
            component = next(
                (
                    c for c in components
                    if c.get('path') == component_id
                    or str(c.get('name', '')).lower() == str(component_id).lower()
                ),
                None
            )
        
        if not component:
            available_ids = [c.get('id') for c in components]
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Component '{component_id}' not found. Available: {', '.join(available_ids)}"
            )
        
        component_path = component.get('path', '')
        print(f"📋 Phase 2: Deep analysis of component '{component.get('name')}' at path '{component_path}'")
        
        # Get repository info from sourceRepo field
        source_repo = app_data.get('sourceRepo', {})
        if isinstance(source_repo, dict):
            owner = source_repo.get('owner')
            repo_name = source_repo.get('repo')
            branch = source_repo.get('branch', 'main')
            
            if owner and repo_name:
                repo_url = f"https://github.com/{owner}/{repo_name}.git"
            else:
                repo_url = None
        else:
            # Fallback: try other field names
            repo_url = app_data.get('repositoryUrl') or app_data.get('repository_url') or app_data.get('repoUrl')
            branch = app_data.get('branch', 'main')
        
        user_id = app_data.get('createdByUserId') or app_data.get('userId') or app_data.get('user_id')
        
        if not repo_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Repository information not found. sourceRepo: {source_repo}, available fields: {list(app_data.keys())}"
            )
        
        # Get GitHub token
        user_doc = db.collection('users').document(user_id).get()
        github_token = None
        if user_doc.exists:
            user_data = user_doc.to_dict()
            github_token = user_data.get('github_access_token')
        
        # Extract owner/repo
        parts = repo_url.rstrip('/').split('/')
        owner = parts[-2]
        repo = parts[-1].replace('.git', '')
        
        # Phase 2: AI-powered deep analysis of selected component
        print(f"→ Triggering AI component analysis for: {component_path}")
        
        try:
            from core.services.ai_code_analyzer import AICodeAnalyzer
            from core.services.github_service import GitHubService
            
            github_service = GitHubService(github_token)
            ai_analyzer = AICodeAnalyzer(github_service)
            
            files_to_read = component.get('files_to_read', [])
            if not files_to_read:
                # Fallback: construct reasonable defaults from component path
                files_to_read = [f"{component_path}/package.json"] if component_path != "/" else ["package.json"]
            
            result = await ai_analyzer.analyze_component(
                owner=owner,
                repo=repo,
                branch=branch,
                component_path=component_path,
                files_to_read=files_to_read
            )
        except Exception as ai_error:
            print(f"✗ AI component analysis failed: {ai_error}")
            import traceback
            traceback.print_exc()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Component analysis failed: {str(ai_error)}"
            )
        
        # Update the component's analysis in the stored data
        for comp in components:
            if comp.get('id') == component_id:
                comp['detailedAnalysis'] = result
                comp['analyzed'] = True
                break
        
        # Merge component analysis into top-level codeAnalysis so deployment guidance works
        # without requiring the frontend to know about nested detailedAnalysis
        merge_fields = [
            'framework', 'language', 'detectedTechStack', 'buildCommand',
            'startCommand', 'installCommand', 'packageManager', 'ports',
            'envVariables', 'staticFiles', 'apiRoutes', 'hasDynamicRoutes',
            'database', 'hasDockerfile', 'dockerConfig', 'buildspec',
            'recommendedDeploymentType', 'frontendFramework', 'backendFramework',
            'aiSummary', 'aiRecommendations', 'securityNotes', 'estimatedComplexity'
        ]
        for field in merge_fields:
            if result.get(field) is not None:
                code_analysis[field] = result[field]
        
        # Update Firestore with component-specific analysis
        from datetime import datetime
        code_analysis['structureOnly'] = False  # Mark as having deep analysis
        code_analysis['lastAnalyzedComponent'] = component_id
        
        db.collection('applications').document(app_id).update({
            'codeAnalysis': code_analysis,
            'codeAnalysisVersion': app_data.get('codeAnalysisVersion', '3.0'),
            'analysis_status': 'COMPLETED',
            'analysis_completed_at': datetime.utcnow().isoformat()
        })
        
        return {
            'status': 'COMPLETED',
            'message': f'Component analysis completed for {component.get("name")}',
            'component_id': component_id,
            'result': result
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Component analysis failed: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Component analysis failed: {str(e)}"
        )


@analysis_router.get("/applications/{app_id}/analysis/result")
async def get_analysis_result(app_id: str):
    """
    Get analysis result for an application.
    
    Args:
        app_id: Application ID
        
    Returns:
        Full analysis result
    """
    try:
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )
        
        app_data = app_doc.to_dict()
        analysis = app_data.get('codeAnalysis')
        
        if not analysis:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No analysis result found"
            )
        
        return {
            'analysis': analysis,
            'version': app_data.get('codeAnalysisVersion', '1.0'),
            'status': app_data.get('analysis_status'),
            'completed_at': app_data.get('analysis_completed_at')
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get result: {str(e)}"
        )


@analysis_router.get("/applications/{app_id}/deployment-guidance")
async def get_deployment_guidance(app_id: str, selected_component: Optional[str] = None):
    """
    Get deployment guidance based on code analysis.
    
    This implements Phase 3 logic:
    - Not deployable: Returns guidance message
    - User must choose: Returns component list
    - Single component: Returns deployment config
    
    Args:
        app_id: Application ID
        selected_component: Component ID if user selected one
        
    Returns:
        Deployment guidance object
    """
    try:
        db = initialize_store()
        app_doc = db.collection('applications').document(app_id).get()
        
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )
        
        app_data = app_doc.to_dict()
        analysis = app_data.get('codeAnalysis')
        analysis_version = app_data.get('codeAnalysisVersion', '1.0')
        source_type = app_data.get('sourceType', 'unknown')
        
        print(f"→ Deployment guidance for {app_id}:")
        print(f"   - sourceType: {source_type}")
        print(f"   - has codeAnalysis: {analysis is not None}")
        print(f"   - analysis_version: {analysis_version}")
        
        if not analysis:
            # Analysis is still running in background — return 202 Accepted
            # so the frontend knows to keep polling instead of treating it as an error
            return {
                "status": "analysis_pending",
                "app_id": app_id,
                "message": "Code analysis is still running. Please try again in a few seconds.",
                "deployable": False,
                "show_deploy_button": False,
                "components": [],
            }
        
        # Build system prompt using AI Prompt Builder
        system_prompt = AIPromptBuilder.build_system_prompt(
            code_analysis=analysis,
            analysis_version=analysis_version,
            selected_component=selected_component
        )
        
        # Determine UI state
        show_deploy_button = AIPromptBuilder.should_show_deploy_button(
            code_analysis=analysis,
            analysis_version=analysis_version,
            selected_component=selected_component  # Pass selected component
        )
        
        components = AIPromptBuilder.get_deployable_components(
            code_analysis=analysis,
            analysis_version=analysis_version
        )
        
        # Enrich components with env variable suggestions and database info
        # so the frontend can show per-component env var sections.
        # IMPORTANT: Only assign database/backend env vars to backend components.
        # Frontend components should NOT get MONGODB_URI, OPENAI_API_KEY etc.
        top_level_env_vars = analysis.get('envVariables', [])
        top_level_database = (analysis.get('database') or '').lower()
        for comp in components:
            is_backend = _is_backend_component(comp)
            # Per-component env vars (if the AI provided them)
            comp_env = comp.get('envVariables', [])
            if not comp_env and top_level_env_vars and is_backend:
                comp['envVariables'] = top_level_env_vars
            # Per-component database info — only for backend
            comp_db = comp.get('database', '')
            if not comp_db and top_level_database and is_backend:
                comp['database'] = top_level_database
            # Derive suggested env vars based on framework + database
            suggested = comp.get('suggestedEnvVars', [])
            if not suggested:
                suggested = _derive_suggested_env_vars(comp)
                if suggested:
                    comp['suggestedEnvVars'] = suggested

        # When user selected a specific component (not fullstack), filter the
        # list so the frontend only shows env-var slots for that component.
        if selected_component and selected_component != 'fullstack_bundle':
            filtered = [c for c in components if c.get('id') == selected_component]
            if not filtered:
                # Fuzzy fallback: match by path or base name
                base_name = selected_component.split('-')[0] if '-' in selected_component else selected_component
                filtered = [
                    c for c in components
                    if c.get('path') == selected_component
                    or (c.get('path') or '').rstrip('/') == base_name
                    or (c.get('id') or '').startswith(base_name)
                ]
            if filtered:
                components = filtered
                print(f"✓ Filtered components for selected_component={selected_component}: {len(components)} component(s)")
                for c in components:
                    print(f"   - {c.get('id')} ({c.get('framework')})")
            else:
                print(f"⚠ No component matched selected_component={selected_component}, returning all {len(components)} components")
        
        # Determine guidance type
        if analysis_version in ("2.0", "3.0"):
            is_deployable = analysis.get('isDeployable', False)
            requires_choice = analysis.get('requiresUserChoice', False)
            
            print(f"🔍 Guidance type determination:")
            print(f"   - is_deployable: {is_deployable}")
            print(f"   - requires_choice: {requires_choice}")
            print(f"   - selected_component: {selected_component}")
            
            if not is_deployable:
                guidance_type = "not_deployable"
            elif requires_choice and not selected_component:
                guidance_type = "component_selector"
            else:
                guidance_type = "deploy_ready"
            
            print(f"   - guidance_type: {guidance_type}")
        else:
            guidance_type = "deploy_ready"
        
        # Include AI-specific data for v3.0
        response = {
            'guidance_type': guidance_type,
            'system_prompt': system_prompt,
            'display_prompt': _clean_prompt_for_display(system_prompt),  # Clean version for frontend
            'show_deploy_button': show_deploy_button,
            'components': components,
            'analysis_version': analysis_version
        }
        
        # Add AI analysis extras for v3.0
        if analysis_version == "3.0":
            response['ai_summary'] = analysis.get('aiSummary')
            response['ai_recommendations'] = analysis.get('aiRecommendations', [])
            response['security_notes'] = analysis.get('securityNotes', [])
            response['estimated_complexity'] = analysis.get('estimatedComplexity')
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get guidance: {str(e)}"
        )


# Phase 5: Migration Endpoints

@analysis_router.post("/applications/{app_id}/migrate-to-v2")
async def migrate_application_to_v2(app_id: str, force: bool = False):
    """
    Migrate an application from v1.0 to v2.0 analysis.
    
    Args:
        app_id: Application ID
        force: Force re-analysis even if v2.0 exists
        
    Returns:
        Migration result
    """
    from core.services.analysis_migration_service import AnalysisMigrationService
    
    try:
        result = await AnalysisMigrationService.migrate_to_v2(app_id, force=force)
        
        if not result['success']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Migration failed')
            )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Migration failed: {str(e)}"
        )


@analysis_router.post("/admin/migrate-all-applications")
async def migrate_all_applications(batch_size: int = 10):
    """
    Migrate all applications with v1.0 analysis to v2.0.
    
    Admin endpoint for bulk migration.
    
    Args:
        batch_size: Number of apps to migrate in parallel
        
    Returns:
        Migration summary
    """
    from core.services.analysis_migration_service import AnalysisMigrationService
    
    try:
        result = await AnalysisMigrationService.migrate_all_applications(batch_size=batch_size)
        return result
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Bulk migration failed: {str(e)}"
        )


@analysis_router.get("/admin/migration-stats")
async def get_migration_stats():
    """
    Get migration statistics across all applications.
    
    Returns:
        Stats dict with version counts and progress
    """
    from core.services.analysis_migration_service import AnalysisMigrationService
    
    try:
        stats = AnalysisMigrationService.get_migration_stats()
        return stats
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get stats: {str(e)}"
        )


@analysis_router.get("/applications/{app_id}/analysis-version")
async def get_analysis_version(app_id: str):
    """
    Get the analysis version for an application.
    
    Args:
        app_id: Application ID
        
    Returns:
        Version info
    """
    from core.services.analysis_migration_service import AnalysisMigrationService
    
    try:
        version = AnalysisMigrationService.get_analysis_version(app_id)
        needs_migration = AnalysisMigrationService.needs_migration(app_id)
        
        return {
            'app_id': app_id,
            'version': version,
            'needs_migration': needs_migration
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get version: {str(e)}"
        )


def _clean_prompt_for_display(system_prompt: str) -> str:
    """
    Clean system prompt for frontend display.
    
    Removes:
    - ** bold markers
    - Bullet points (- )
    - Section headers with **
    - Extra formatting
    
    Returns clean, human-friendly text.
    """
    import re
    
    # Split into lines
    lines = system_prompt.split('\n')
    cleaned_lines = []
    
    for line in lines:
        # Skip lines that are pure formatting or instructions
        if line.strip().startswith('**Your Task:**'):
            break  # Stop at "Your Task" section
        if line.strip().startswith('**Infrastructure Guidelines:**'):
            break
        if line.strip().startswith('**RULES:**'):
            break
        if line.strip().startswith('DEPLOY_READY'):
            continue
        if line.strip().startswith('You are a deployment assistant'):
            continue
        if not line.strip():
            continue
            
        # Remove ** markers
        cleaned = line.replace('**', '')
        
        # Remove bullet points but keep the text
        cleaned = re.sub(r'^[\s]*-[\s]+', '', cleaned)
        
        # Only add non-empty lines
        if cleaned.strip():
            cleaned_lines.append(cleaned.strip())
    
    # Join with proper spacing
    result = '\n\n'.join(cleaned_lines)
    
    # If result is empty or too short, return a simple message
    if len(result) < 50:
        return "Your application is ready for deployment. I'll help you configure the AWS infrastructure."
    
    return result


def _derive_suggested_env_vars(component: dict) -> list[dict]:
    """
    Derive suggested environment variables based on component's
    framework, database, and detected env variables.

    NOTE: Disabled — user manages env vars manually. Returns empty list.
    """
    return []


def _is_backend_component(component: dict) -> bool:
    """
    Determine if a component is a backend (server-side) component.
    Frontend components (React, Vue, Angular, Next.js static) should not
    receive database or backend-only env var suggestions.
    """
    framework = (component.get("framework") or "").lower()
    comp_id = (component.get("id") or "").lower()
    comp_path = (component.get("path") or "").lower()
    name = (component.get("name") or "").lower()
    
    # Check component ID/path/name for backend indicators
    backend_indicators = ["backend", "server", "api", "bapi"]
    if any(ind in comp_id or ind in comp_path or ind in name for ind in backend_indicators):
        return True
    
    # Check framework for backend indicators
    backend_frameworks = [
        "express", "fastify", "nest", "koa", "hapi", "flask", "django",
        "fastapi", "spring", "rails", "laravel", "gin", "actix",
    ]
    if any(fw in framework for fw in backend_frameworks):
        return True
    
    # Frontend frameworks — explicitly NOT backend
    frontend_frameworks = [
        "react", "vue", "angular", "svelte", "nextjs", "next.js",
        "nuxt", "gatsby", "astro", "remix",
    ]
    if any(fw in framework for fw in frontend_frameworks):
        return False
    
    # Default: if path contains "backend" or "server", treat as backend
    return any(ind in comp_path for ind in backend_indicators)
