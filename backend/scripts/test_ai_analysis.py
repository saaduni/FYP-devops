"""
Test AI-powered repository analysis.
"""

import asyncio
import sys
import os
import json

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

async def test_analysis():
    """Test AI analysis on a sample repository."""
    
    from core.services.ai_code_analyzer import AICodeAnalyzer
    from core.services.github_service import GitHubService
    
    # Test with a public repo
    owner = "Icecubesaad"
    repo = "CodeConnect"
    branch = "main"
    
    print("=" * 60)
    print("Testing AI-Powered Repository Analysis")
    print("=" * 60)
    print(f"\nRepository: {owner}/{repo}")
    print(f"Branch: {branch}")
    print(f"\nOpenRouter API Key: {'✓ Set' if os.getenv('OPENROUTER_API_KEY') else '✗ Not set'}")
    print(f"OpenRouter Model: {os.getenv('OPENROUTER_MODEL', 'xiaomi/mimo-v2-flash')}")
    
    try:
        # Initialize analyzer
        github_service = GitHubService(None)  # No token needed for public repos
        analyzer = AICodeAnalyzer(github_service)
        
        print(f"\n🤖 Running AI analysis...")
        
        # Run analysis
        result = await analyzer.analyze_repository(
            owner=owner,
            repo=repo,
            branch=branch
        )
        
        print(f"\n{'='*60}")
        print("Analysis Results:")
        print(f"{'='*60}\n")
        
        print(f"Version: {result.get('codeAnalysisVersion', '3.0')}")
        print(f"Deployable: {result.get('isDeployable', False)}")
        print(f"Requires Choice: {result.get('requiresUserChoice', False)}")
        print(f"Framework: {result.get('framework', 'Unknown')}")
        print(f"App Type: {result.get('appType', 'unknown')}")
        print(f"Monorepo: {result.get('isMonorepo', False)}")
        
        if result.get('aiSummary'):
            print(f"\nAI Summary:")
            print(f"  {result['aiSummary']}")
        
        components = result.get('deployableComponents', [])
        if components:
            print(f"\nDeployable Components ({len(components)}):")
            for comp in components:
                print(f"  - {comp.get('name')} ({comp.get('framework')}) at {comp.get('path')}")
        
        if result.get('aiRecommendations'):
            print(f"\nAI Recommendations:")
            for rec in result['aiRecommendations']:
                print(f"  • {rec}")
        
        print(f"\n{'='*60}")
        print("✓ Test completed successfully!")
        print(f"{'='*60}")
        
        # Save full result to file
        output_file = 'ai_analysis_result.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2)
        print(f"\nFull results saved to: {output_file}")
        
        return True
        
    except Exception as e:
        print(f"\n{'='*60}")
        print(f"✗ Test failed: {str(e)}")
        print(f"{'='*60}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = asyncio.run(test_analysis())
    sys.exit(0 if success else 1)
