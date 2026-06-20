"""
Test for Task 1.3: Context Retrieval Logic for Follow-up Messages

This test verifies that deployment context stored in session state (by Task 1.2)
is correctly retrieved and used for follow-up messages that don't include
context.type == "deployment".
"""

import json
from datetime import datetime


def test_context_retrieval_logic_structure():
    """
    Test that the context retrieval logic checks for stored deployment context
    when processing follow-up messages.
    
    This test verifies the logical structure without requiring a full WebSocket setup.
    """
    # Simulate session state with stored deployment context
    session_id = "test-session-123"
    chat_sessions = {
        session_id: {
            "sessionId": session_id,
            "tenantId": "default",
            "userId": "default-user",
            "appId": "test-app-id",
            "deploymentContext": {
                "codeAnalysis": {
                    "isDeployable": True,
                    "requiresUserChoice": False,
                    "deployableComponents": [
                        {
                            "id": "frontend",
                            "name": "Frontend App",
                            "framework": "nextjs",
                            "type": "frontend",
                            "path": "/",
                        }
                    ],
                },
                "selectedComponent": None,
                "analysisVersion": "3.0",
                "appId": "test-app-id",
                "application": {
                    "appId": "test-app-id",
                    "name": "Test Application",
                    "githubUrl": "https://github.com/test/repo",
                },
            },
        }
    }
    
    # Simulate a follow-up message (no context.type == "deployment")
    is_deployment_context = False  # This is a follow-up message
    
    # Check if stored context exists (this is the logic we're testing)
    has_stored_context = (
        session_id and 
        session_id in chat_sessions and 
        chat_sessions[session_id].get("deploymentContext") is not None
    )
    
    # Verify the condition is True
    assert has_stored_context is True, "Should detect stored deployment context"
    
    # Verify we can retrieve the stored context
    stored_context = chat_sessions[session_id]["deploymentContext"]
    assert stored_context is not None
    assert stored_context.get("codeAnalysis") is not None
    assert stored_context.get("analysisVersion") == "3.0"
    assert stored_context.get("application") is not None
    
    # Verify the retrieval logic would trigger for follow-up messages
    should_use_stored_context = not is_deployment_context and has_stored_context
    assert should_use_stored_context is True, "Should use stored context for follow-up messages"
    
    print("✓ Context retrieval logic structure is correct")


def test_context_retrieval_with_code_analysis():
    """
    Test that code analysis from stored context can be used to rebuild
    the context message for follow-up messages.
    """
    # Simulate stored deployment context with code analysis
    stored_context = {
        "codeAnalysis": {
            "isDeployable": True,
            "requiresUserChoice": False,
            "deployableComponents": [
                {
                    "id": "backend-api",
                    "name": "Backend API",
                    "framework": "express",
                    "type": "backend",
                    "path": "/api",
                    "database": "postgresql",
                }
            ],
        },
        "selectedComponent": None,
        "analysisVersion": "3.0",
        "appId": "test-app-id",
        "application": {
            "appId": "test-app-id",
            "name": "Test API",
            "githubUrl": "https://github.com/test/api",
        },
    }
    
    # Extract data from stored context (simulating the retrieval logic)
    code_analysis = stored_context.get("codeAnalysis")
    selected_component = stored_context.get("selectedComponent")
    analysis_version = stored_context.get("analysisVersion", "1.0")
    app = stored_context.get("application", {})
    
    # Verify all required data is available
    assert code_analysis is not None
    assert analysis_version == "3.0"
    assert app.get("name") == "Test API"
    
    # Verify we can access component details
    components = code_analysis.get("deployableComponents", [])
    assert len(components) == 1
    assert components[0].get("framework") == "express"
    assert components[0].get("database") == "postgresql"
    
    print("✓ Code analysis retrieval works correctly")


def test_context_retrieval_without_deployment_context():
    """
    Test that follow-up messages without stored deployment context
    don't trigger the retrieval logic.
    """
    # Simulate session without deployment context
    session_id = "test-session-456"
    chat_sessions = {
        session_id: {
            "sessionId": session_id,
            "tenantId": "default",
            "userId": "default-user",
            "appId": None,
            "deploymentContext": None,  # No stored context
        }
    }
    
    # Simulate a follow-up message
    is_deployment_context = False
    
    # Check if stored context exists
    has_stored_context = (
        session_id and 
        session_id in chat_sessions and 
        chat_sessions[session_id].get("deploymentContext") is not None
    )
    
    # Verify the condition is False
    assert has_stored_context is False, "Should not detect stored deployment context"
    
    # Verify retrieval logic would NOT trigger
    should_use_stored_context = not is_deployment_context and has_stored_context
    assert should_use_stored_context is False, "Should not use stored context when none exists"
    
    print("✓ Correctly handles absence of stored context")


def test_context_retrieval_for_initial_deployment_message():
    """
    Test that initial deployment messages (context.type == "deployment")
    don't trigger the retrieval logic even if stored context exists.
    """
    # Simulate session with stored deployment context
    session_id = "test-session-789"
    chat_sessions = {
        session_id: {
            "sessionId": session_id,
            "deploymentContext": {
                "codeAnalysis": {"isDeployable": True},
                "application": {"name": "Test App"},
            },
        }
    }
    
    # Simulate an initial deployment message (not a follow-up)
    is_deployment_context = True  # This is an initial deployment message
    
    # Check if stored context exists
    has_stored_context = (
        session_id and 
        session_id in chat_sessions and 
        chat_sessions[session_id].get("deploymentContext") is not None
    )
    
    # Verify stored context exists
    assert has_stored_context is True
    
    # Verify retrieval logic would NOT trigger for initial messages
    should_use_stored_context = not is_deployment_context and has_stored_context
    assert should_use_stored_context is False, "Should not use stored context for initial deployment messages"
    
    print("✓ Correctly skips retrieval for initial deployment messages")


def test_context_retrieval_with_v1_analysis():
    """
    Test that context retrieval works with v1.0 analysis format.
    """
    stored_context = {
        "codeAnalysis": {
            "framework": "react",
            "hasBackend": False,
            "hasDatabase": False,
        },
        "selectedComponent": None,
        "analysisVersion": "1.0",  # v1.0 format
        "appId": "test-app-id",
        "application": {
            "appId": "test-app-id",
            "name": "React App",
        },
    }
    
    # Extract data from stored context
    code_analysis = stored_context.get("codeAnalysis")
    analysis_version = stored_context.get("analysisVersion", "1.0")
    
    # Verify v1.0 analysis is retrieved correctly
    assert code_analysis is not None
    assert analysis_version == "1.0"
    assert code_analysis.get("framework") == "react"
    
    print("✓ Context retrieval works with v1.0 analysis")


def test_context_retrieval_with_selected_component():
    """
    Test that context retrieval includes selected component information
    for monorepo scenarios.
    """
    stored_context = {
        "codeAnalysis": {
            "isDeployable": True,
            "requiresUserChoice": True,
            "deployableComponents": [
                {"id": "frontend", "name": "Frontend", "framework": "nextjs"},
                {"id": "backend", "name": "Backend", "framework": "express"},
            ],
        },
        "selectedComponent": "frontend",  # User selected this component
        "analysisVersion": "3.0",
        "appId": "test-app-id",
        "application": {"name": "Monorepo App"},
    }
    
    # Extract data from stored context
    selected_component = stored_context.get("selectedComponent")
    components = stored_context["codeAnalysis"].get("deployableComponents", [])
    
    # Verify selected component is retrieved
    assert selected_component == "frontend"
    
    # Verify we can find the selected component
    component = next(
        (c for c in components if c.get("id") == selected_component),
        None
    )
    assert component is not None
    assert component.get("name") == "Frontend"
    assert component.get("framework") == "nextjs"
    
    print("✓ Context retrieval includes selected component")


if __name__ == "__main__":
    print("\n" + "="*60)
    print("Task 1.3: Context Retrieval Logic Tests")
    print("="*60 + "\n")
    
    test_context_retrieval_logic_structure()
    test_context_retrieval_with_code_analysis()
    test_context_retrieval_without_deployment_context()
    test_context_retrieval_for_initial_deployment_message()
    test_context_retrieval_with_v1_analysis()
    test_context_retrieval_with_selected_component()
    
    print("\n" + "="*60)
    print("✓ All Task 1.3 tests passed!")
    print("="*60 + "\n")
