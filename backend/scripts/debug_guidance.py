"""
Debug deployment guidance to see why deploy button isn't showing.
"""

import sys
import os
import json

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

def debug_guidance(app_id):
    """Debug guidance for an application."""
    
    from core.database.firebase import initialize_store
    from core.services.ai_prompt_builder import AIPromptBuilder
    
    db = initialize_store()
    app_doc = db.collection('applications').document(app_id).get()
    
    if not app_doc.exists:
        print(f"✗ Application not found: {app_id}")
        return False
    
    app_data = app_doc.to_dict()
    analysis = app_data.get('codeAnalysis')
    version = app_data.get('codeAnalysisVersion', '1.0')
    
    print("=" * 60)
    print(f"Application: {app_data.get('name')}")
    print(f"Analysis Version: {version}")
    print("=" * 60)
    
    if not analysis:
        print("\n✗ No analysis data found")
        return False
    
    print(f"\nAnalysis Data:")
    print(f"  isDeployable: {analysis.get('isDeployable')}")
    print(f"  requiresUserChoice: {analysis.get('requiresUserChoice')}")
    print(f"  appType: {analysis.get('appType')}")
    print(f"  framework: {analysis.get('framework')}")
    
    components = analysis.get('deployableComponents', [])
    print(f"  deployableComponents: {len(components)} components")
    for comp in components:
        print(f"    - {comp.get('name')} ({comp.get('framework')}) at {comp.get('path')}")
    
    # Test guidance generation
    print(f"\n{'='*60}")
    print("Testing Guidance Generation:")
    print(f"{'='*60}\n")
    
    # Build system prompt
    system_prompt = AIPromptBuilder.build_system_prompt(
        code_analysis=analysis,
        analysis_version=version,
        selected_component=None
    )
    
    print("System Prompt Preview (first 500 chars):")
    print(system_prompt[:500])
    print("...\n")
    
    # Check deploy button
    show_button = AIPromptBuilder.should_show_deploy_button(
        code_analysis=analysis,
        analysis_version=version
    )
    
    print(f"Should Show Deploy Button: {show_button}")
    
    # Get components
    components_list = AIPromptBuilder.get_deployable_components(
        code_analysis=analysis,
        analysis_version=version
    )
    
    print(f"Components for Selector: {len(components_list)}")
    
    # Determine guidance type
    is_deployable = analysis.get('isDeployable', False)
    requires_choice = analysis.get('requiresUserChoice', False)
    
    if not is_deployable:
        guidance_type = "not_deployable"
    elif requires_choice:
        guidance_type = "component_selector"
    else:
        guidance_type = "deploy_ready"
    
    print(f"Guidance Type: {guidance_type}")
    
    print(f"\n{'='*60}")
    print("Expected API Response:")
    print(f"{'='*60}\n")
    
    expected = {
        'guidance_type': guidance_type,
        'show_deploy_button': show_button,
        'components': components_list,
        'analysis_version': version
    }
    
    print(json.dumps(expected, indent=2))
    
    return True

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python debug_guidance.py <app-id>")
        sys.exit(1)
    
    debug_guidance(sys.argv[1])
