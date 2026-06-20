import json

from backend.api.core.services.ai_code_analyzer import AICodeAnalyzer


def _context(
    root_files=None,
    root_dirs=None,
    files=None,
    subdirectories=None,
):
    root_files = root_files or []
    root_dirs = root_dirs or []
    return {
        "root_structure": (
            [{"name": f, "type": "file"} for f in root_files]
            + [{"name": d, "type": "dir"} for d in root_dirs]
        ),
        "files": files or {},
        "subdirectories": subdirectories or {},
    }


def test_frontend_only_does_not_clobber_existing_api_routes():
    analyzer = AICodeAnalyzer()
    result = {
        "hasFrontend": True,
        "hasBackend": False,
        "apiRoutes": True,
        "recommendedDeploymentType": "ecs_app",
        "appType": "frontend_only",
    }
    ctx = _context(
        root_files=["package.json"],
        files={
            "package.json": json.dumps(
                {
                    "dependencies": {
                        "react": "^18.0.0",
                        "next": "^14.0.0",
                    }
                }
            )
        },
    )

    updated = analyzer._apply_context_heuristics(result, ctx)

    assert updated["apiRoutes"] is True
    assert updated["recommendedDeploymentType"] == "ecs_app"


def test_frontend_only_with_api_hints_is_not_forced_to_static_site():
    analyzer = AICodeAnalyzer()
    result = {
        "hasFrontend": True,
        "hasBackend": False,
        "apiRoutes": False,
        "recommendedDeploymentType": None,
        "appType": "frontend_only",
    }
    ctx = _context(
        root_files=["package.json"],
        files={
            "package.json": json.dumps(
                {
                    "dependencies": {
                        "react": "^18.0.0",
                        "axios": "^1.0.0",
                    }
                }
            )
        },
        subdirectories={
            "src": [{"name": "api.js", "type": "file"}],
        },
    )

    updated = analyzer._apply_context_heuristics(result, ctx)

    assert updated.get("usesExternalApi") is True
    assert updated.get("recommendedDeploymentType") is None


def test_static_nextjs_overrides_ai_ecs_recommendation_to_static_site():
    """
    Regression for user report: "even when the site is static only, it's
    recommending ECS".

    When the AI upstream returns `recommendedDeploymentType: ecs_app` but
    the heuristics prove the repo is an explicitly static-export Next.js
    app with no API routes, no dynamic routes, and no external-API calls,
    we MUST rewrite the recommendation to `static_site`.
    """
    analyzer = AICodeAnalyzer()
    result = {
        "hasFrontend": True,
        "hasBackend": False,
        "apiRoutes": False,
        "hasDynamicRoutes": False,
        # AI picked ecs_app — incorrect for a static portfolio.
        "recommendedDeploymentType": "ecs_app",
        "appType": "frontend_only",
    }
    ctx = _context(
        root_files=["package.json", "next.config.js"],
        files={
            "package.json": json.dumps(
                {
                    "dependencies": {
                        "next": "^14.0.0",
                        "react": "^18.0.0",
                    }
                }
            ),
            "next.config.js": "module.exports = { output: 'export' };",
        },
        subdirectories={"src": [{"name": "main.tsx", "type": "file"}]},
    )

    updated = analyzer._apply_context_heuristics(result, ctx)

    assert updated["staticFiles"] is True
    assert updated["recommendedDeploymentType"] == "static_site"


def test_plain_nextjs_without_static_export_stays_runtime_backed():
    analyzer = AICodeAnalyzer()
    result = {
        "hasFrontend": True,
        "hasBackend": False,
        "apiRoutes": False,
        "hasDynamicRoutes": False,
        "recommendedDeploymentType": None,
        "appType": "frontend_only",
        "framework": "Next.js",
    }
    ctx = _context(
        root_files=["package.json", "next.config.js"],
        files={
            "package.json": json.dumps(
                {
                    "dependencies": {
                        "next": "^14.0.0",
                        "react": "^18.0.0",
                    }
                }
            ),
            "next.config.js": "module.exports = {};",
        },
        subdirectories={"src": [{"name": "page.tsx", "type": "file"}]},
    )

    updated = analyzer._apply_context_heuristics(result, ctx)

    assert updated.get("recommendedDeploymentType") != "static_site"


def test_frontend_only_without_api_hints_defaults_to_static_site():
    analyzer = AICodeAnalyzer()
    result = {
        "hasFrontend": True,
        "hasBackend": False,
        "apiRoutes": False,
        "recommendedDeploymentType": None,
        "appType": "frontend_only",
    }
    ctx = _context(
        root_files=["package.json", "index.html"],
        files={
            "package.json": json.dumps(
                {
                    "dependencies": {
                        "react": "^18.0.0",
                    }
                }
            )
        },
        subdirectories={"src": [{"name": "main.tsx", "type": "file"}]},
    )

    updated = analyzer._apply_context_heuristics(result, ctx)

    assert updated["staticFiles"] is True
    assert updated["recommendedDeploymentType"] == "static_site"
