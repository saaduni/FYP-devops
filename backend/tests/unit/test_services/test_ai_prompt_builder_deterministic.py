from backend.api.core.services.ai_prompt_builder import AIPromptBuilder


def test_v3_prompt_includes_deterministic_context_block():
    code_analysis = {
        "isDeployable": True,
        "requiresUserChoice": False,
        "deployableComponents": [
            {
                "id": "frontend",
                "name": "Frontend",
                "type": "frontend",
                "framework": "React",
                "path": "frontend",
                "buildCommand": "npm run build",
                "startCommand": "npm run start",
                "port": 3000,
                "database": None,
                "hasApiRoutes": False,
                "hasDynamicRoutes": False,
            }
        ],
        "aiSummary": "Static frontend with external API calls.",
        "aiRecommendations": [],
        "securityNotes": [],
        "estimatedComplexity": "simple",
        "deterministicProfile": {
            "recommendedDeploymentHint": "static_site_with_external_api",
            "dependencySummary": {"computeHeavy": []},
            "networkMapping": {
                "totalMatches": 3,
                "internalMatches": 0,
                "externalMatches": 2,
            },
        },
    }

    prompt = AIPromptBuilder._build_v3_prompt(code_analysis, selected_component="frontend")
    assert "Deterministic Static Analysis" in prompt
    assert "static_site_with_external_api" in prompt
    assert "Network calls: 3" in prompt
