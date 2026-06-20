"""
Standalone test for _extract_app_characteristics helper method.
Task 2.1 - AI Deployment Recommendation Context Fix

This test can be run without pytest or other dependencies.
"""

from typing import Dict


def _extract_app_characteristics(component: Dict) -> Dict:
    """
    Extract application characteristics to determine appropriate AWS services.
    
    Args:
        component: Component dict with framework, type, database, buildCommand, etc.
        
    Returns:
        Dict with:
            - isStatic: bool - Static site with no backend
            - hasApiRoutes: bool - Has API/backend routes
            - hasDatabase: bool - Uses a database
            - isServerless: bool - Serverless-appropriate pattern
            - isContainerized: bool - Has containerization support
    """
    comp_type = component.get('type', 'frontend')
    framework = component.get('framework', '').lower()
    db_string = component.get('database')
    build_command = component.get('buildCommand', '')
    
    # Check for database
    has_database = bool(
        db_string and 
        db_string not in ('None detected', 'None', 'null', None, '')
    )
    
    # Check for API routes
    has_api_routes = comp_type in ('backend', 'fullstack', 'api')
    
    # Check if static site
    # Static if: frontend type AND no database AND no API routes
    is_static = (
        comp_type == 'frontend' and 
        not has_database and 
        not has_api_routes
    )
    
    # Check for serverless patterns
    # Serverless if: framework indicates serverless OR single function pattern
    serverless_frameworks = [
        'aws-lambda', 'lambda', 'serverless', 
        'netlify-functions', 'vercel-functions',
        'cloudflare-workers'
    ]
    is_serverless = any(sf in framework for sf in serverless_frameworks)
    
    # Check for containerization
    # Containerized if: has Dockerfile OR framework supports containers
    container_frameworks = [
        'docker', 'kubernetes', 'k8s', 
        'ecs', 'fargate', 'container'
    ]
    is_containerized = (
        any(cf in framework for cf in container_frameworks) or
        'docker' in build_command.lower()
    )
    
    return {
        'isStatic': is_static,
        'hasApiRoutes': has_api_routes,
        'hasDatabase': has_database,
        'isServerless': is_serverless,
        'isContainerized': is_containerized
    }


def run_tests():
    """Run all tests for _extract_app_characteristics."""
    tests_passed = 0
    tests_failed = 0
    
    # Test 1: Static frontend with no database and no API
    print("Test 1: Static frontend with no database and no API")
    component = {
        'type': 'frontend',
        'framework': 'Next.js',
        'database': None,
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isStatic'] is True, f"Expected isStatic=True, got {result['isStatic']}"
    assert result['hasApiRoutes'] is False, f"Expected hasApiRoutes=False, got {result['hasApiRoutes']}"
    assert result['hasDatabase'] is False, f"Expected hasDatabase=False, got {result['hasDatabase']}"
    print("✓ Test 1 passed\n")
    tests_passed += 1
    
    # Test 2: Backend with API routes
    print("Test 2: Backend with API routes")
    component = {
        'type': 'backend',
        'framework': 'Express',
        'database': None,
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isStatic'] is False, f"Expected isStatic=False, got {result['isStatic']}"
    assert result['hasApiRoutes'] is True, f"Expected hasApiRoutes=True, got {result['hasApiRoutes']}"
    assert result['hasDatabase'] is False, f"Expected hasDatabase=False, got {result['hasDatabase']}"
    print("✓ Test 2 passed\n")
    tests_passed += 1
    
    # Test 3: Fullstack with database
    print("Test 3: Fullstack with database")
    component = {
        'type': 'fullstack',
        'framework': 'Next.js',
        'database': 'PostgreSQL',
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isStatic'] is False, f"Expected isStatic=False, got {result['isStatic']}"
    assert result['hasApiRoutes'] is True, f"Expected hasApiRoutes=True, got {result['hasApiRoutes']}"
    assert result['hasDatabase'] is True, f"Expected hasDatabase=True, got {result['hasDatabase']}"
    print("✓ Test 3 passed\n")
    tests_passed += 1
    
    # Test 4: Database detection with 'None detected'
    print("Test 4: Database detection with 'None detected'")
    component = {
        'type': 'frontend',
        'framework': 'React',
        'database': 'None detected',
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['hasDatabase'] is False, f"Expected hasDatabase=False, got {result['hasDatabase']}"
    print("✓ Test 4 passed\n")
    tests_passed += 1
    
    # Test 5: Serverless with aws-lambda framework
    print("Test 5: Serverless with aws-lambda framework")
    component = {
        'type': 'backend',
        'framework': 'aws-lambda',
        'database': None,
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isServerless'] is True, f"Expected isServerless=True, got {result['isServerless']}"
    print("✓ Test 5 passed\n")
    tests_passed += 1
    
    # Test 6: Containerized with docker in framework
    print("Test 6: Containerized with docker in framework")
    component = {
        'type': 'backend',
        'framework': 'Docker',
        'database': None,
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isContainerized'] is True, f"Expected isContainerized=True, got {result['isContainerized']}"
    print("✓ Test 6 passed\n")
    tests_passed += 1
    
    # Test 7: Containerized with docker in build command
    print("Test 7: Containerized with docker in build command")
    component = {
        'type': 'backend',
        'framework': 'Node.js',
        'database': None,
        'buildCommand': 'docker build -t myapp .'
    }
    result = _extract_app_characteristics(component)
    assert result['isContainerized'] is True, f"Expected isContainerized=True, got {result['isContainerized']}"
    print("✓ Test 7 passed\n")
    tests_passed += 1
    
    # Test 8: API type
    print("Test 8: API type")
    component = {
        'type': 'api',
        'framework': 'FastAPI',
        'database': None,
        'buildCommand': 'pip install -r requirements.txt'
    }
    result = _extract_app_characteristics(component)
    assert result['hasApiRoutes'] is True, f"Expected hasApiRoutes=True, got {result['hasApiRoutes']}"
    print("✓ Test 8 passed\n")
    tests_passed += 1
    
    # Test 9: Case insensitive framework detection
    print("Test 9: Case insensitive framework detection")
    component = {
        'type': 'backend',
        'framework': 'AWS-LAMBDA',
        'database': None,
        'buildCommand': 'npm run build'
    }
    result = _extract_app_characteristics(component)
    assert result['isServerless'] is True, f"Expected isServerless=True, got {result['isServerless']}"
    print("✓ Test 9 passed\n")
    tests_passed += 1
    
    # Test 10: Missing fields defaults
    print("Test 10: Missing fields defaults")
    component = {}
    result = _extract_app_characteristics(component)
    assert result['isStatic'] is True, f"Expected isStatic=True, got {result['isStatic']}"
    assert result['hasApiRoutes'] is False, f"Expected hasApiRoutes=False, got {result['hasApiRoutes']}"
    assert result['hasDatabase'] is False, f"Expected hasDatabase=False, got {result['hasDatabase']}"
    print("✓ Test 10 passed\n")
    tests_passed += 1
    
    print(f"\n{'='*60}")
    print(f"Test Results: {tests_passed} passed, {tests_failed} failed")
    print(f"{'='*60}")
    
    return tests_passed, tests_failed


if __name__ == '__main__':
    try:
        passed, failed = run_tests()
        if failed > 0:
            exit(1)
        else:
            print("\n✓ All tests passed!")
            exit(0)
    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        exit(1)
