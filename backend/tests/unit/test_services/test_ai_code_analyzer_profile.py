from backend.api.core.services.ai_code_analyzer import AICodeAnalyzer


def test_should_prune_noise_paths():
    assert AICodeAnalyzer._should_prune_path("node_modules/react/index.js", False) is True
    assert AICodeAnalyzer._should_prune_path(".git/config", False) is True
    assert AICodeAnalyzer._should_prune_path("frontend/package-lock.json", False) is True
    assert AICodeAnalyzer._should_prune_path("frontend/src/main.tsx", False) is False


def test_deterministic_profile_detects_nextjs_dynamic_signals():
    analyzer = AICodeAnalyzer()
    context = {
        "all_paths": [
            "package.json",
            "next.config.js",
            "src/app/[id]/page.tsx",
            "src/app/api/users/route.ts",
            "src/app/page.tsx",
        ],
        "files": {
            "package.json": '{"dependencies":{"next":"14.2.0","react":"18.2.0"}}',
            "next.config.js": "export default { output: 'export' }",
            "src/app/page.tsx": "export default function Page() { return null }",
        },
        "root_structure": [],
        "pruned_path_count": 0,
    }

    profile = analyzer._build_deterministic_profile(context)
    next_rules = profile["frameworkRules"]["next"]
    assert next_rules["detected"] is True
    assert next_rules["staticExport"] is True
    assert next_rules["hasApiRoutes"] is True
    assert next_rules["hasDynamicRoutes"] is True
    assert profile["recommendedDeploymentHint"] == "ecs_app"


def test_deterministic_profile_network_mapping_internal_and_external():
    analyzer = AICodeAnalyzer()
    context = {
        "all_paths": ["src/api.js", "src/main.tsx"],
        "files": {
            "src/api.js": "fetch('/api/users'); axios.get('https://third-party.com/x')",
            "src/main.tsx": "const x = new XMLHttpRequest()",
        },
        "root_structure": [],
        "pruned_path_count": 0,
    }

    profile = analyzer._build_deterministic_profile(context)
    network = profile["networkMapping"]
    assert network["hasNetworkCalls"] is True
    assert network["totalMatches"] >= 2


def test_heuristics_promote_compute_heavy_to_ecs():
    analyzer = AICodeAnalyzer()
    context = {
        "all_paths": ["requirements.txt", "main.py"],
        "files": {
            "requirements.txt": "fastapi\ntorch\n",
            "main.py": "print('hello')",
        },
        "root_structure": [],
        "pruned_path_count": 0,
    }
    context["deterministicProfile"] = analyzer._build_deterministic_profile(context)

    result = {
        "hasFrontend": False,
        "hasBackend": True,
        "apiRoutes": True,
        "recommendedDeploymentType": None,
        "appType": "api",
    }
    updated = analyzer._apply_context_heuristics(result, context)
    assert updated["computeHeavyWorkload"] is True
    assert updated["recommendedDeploymentType"] == "ecs_app"


import pytest

def test_enhanced_pattern_matching_detects_query_graphql():
    analyzer = AICodeAnalyzer()
    
    # 1. Test react-query, apollo client, and trpc patterns
    file_contents = {
        "src/hooks/useUsers.ts": "import { useQuery } from '@tanstack/react-query'; ...",
        "src/api/graphql.ts": "import { gql } from '@apollo/client'; const GET_USERS = gql`query { users { id } }`;",
        "src/utils/trpc.ts": "const client = createTRPCClient<AppRouter>({ ... });",
        "src/other.ts": "console.log('hello world');"
    }
    
    network = analyzer._detect_network_calls(file_contents, list(file_contents.keys()))
    assert network["hasNetworkCalls"] is True
    assert network["unknownMatches"] == 3  # react-query, gql/apollo, trpc should all match
    
    # Check that they show up in samples
    patterns = {sample["pattern"] for sample in network["samples"]}
    assert "react-query" in patterns
    assert "graphql" in patterns
    assert "trpc" in patterns


@pytest.mark.asyncio
async def test_two_pass_dynamic_file_selection(monkeypatch):
    analyzer = AICodeAnalyzer()
    
    # Mock OPENROUTER_API_KEY to ensure it is not skipped
    monkeypatch.setattr("backend.api.core.services.ai_code_analyzer.OPENROUTER_API_KEY", "dummy-key")
    
    # Mock _call_openrouter to return a JSON array
    async def mock_call_openrouter(messages, max_tokens=4000):
        return '["src/utils/api.ts", "invalid/file.ts", "package.json"]'
        
    monkeypatch.setattr(analyzer, "_call_openrouter", mock_call_openrouter)
    
    all_paths = ["src/utils/api.ts", "package.json", "src/index.ts"]
    base_files = {
        "package.json": '{"dependencies": {}}'
    }
    
    selected_files = await analyzer._plan_files_to_scan_with_llm(all_paths, base_files)
    
    # "invalid/file.ts" should be filtered out because it is not in all_paths
    assert "src/utils/api.ts" in selected_files
    assert "package.json" in selected_files
    assert "invalid/file.ts" not in selected_files
    assert len(selected_files) == 2

