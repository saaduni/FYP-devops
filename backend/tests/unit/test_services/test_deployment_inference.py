import json
from pathlib import Path

from backend.api.core.services.codebuild_service import CodeBuildService
from backend.api.core.services.deployment_inference import (
    collect_project_evidence,
    infer_node_deployment_strategy,
)


def test_infer_pure_static_without_package_json(tmp_path: Path):
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")

    evidence = collect_project_evidence(tmp_path)
    strategy = infer_node_deployment_strategy(
        package_json=None,
        root_files=evidence["root_files"],
        root_dirs=evidence["root_dirs"],
        existing_paths=evidence["existing_paths"],
    )

    assert strategy["project_type"] == "pure_static"
    assert strategy["requires_install"] is False
    assert strategy["requires_build"] is False
    assert strategy["install_command"] is None
    assert strategy["build_command"] is None
    assert strategy["static_source_dir"] == "."


def test_infer_prebuilt_static_with_package_json_and_dist(tmp_path: Path):
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "site", "dependencies": {"react": "^18.0.0"}}),
        encoding="utf-8",
    )
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")

    evidence = collect_project_evidence(tmp_path)
    strategy = infer_node_deployment_strategy(
        package_json=json.loads((tmp_path / "package.json").read_text(encoding="utf-8")),
        root_files=evidence["root_files"],
        root_dirs=evidence["root_dirs"],
        existing_paths=evidence["existing_paths"],
        lockfiles=[],
    )

    assert strategy["project_type"] == "prebuilt_static"
    assert strategy["requires_install"] is False
    assert strategy["requires_build"] is False
    assert strategy["static_source_dir"] == "dist"


def test_infer_node_static_with_build_script(tmp_path: Path):
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "site",
                "scripts": {"build": "vite build"},
                "dependencies": {"react": "^18.0.0", "vite": "^5.0.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")

    evidence = collect_project_evidence(tmp_path)
    strategy = infer_node_deployment_strategy(
        package_json=json.loads((tmp_path / "package.json").read_text(encoding="utf-8")),
        root_files=evidence["root_files"],
        root_dirs=evidence["root_dirs"],
        existing_paths=evidence["existing_paths"],
        lockfiles=["package-lock.json"],
    )

    assert strategy["project_type"] == "node_static"
    assert strategy["requires_install"] is True
    assert strategy["requires_build"] is True
    assert strategy["install_command"] == "npm ci"
    assert strategy["build_command"] == "vite build"


def test_generate_buildspec_skips_npm_for_static_publish():
    service = CodeBuildService.__new__(CodeBuildService)

    buildspec = service._generate_buildspec(
        {
            "framework": "static_html",
            "component_path": "",
            "requires_build": False,
            "static_source_dir": ".",
            "output_directory": "dist",
        }
    )

    assert "npm install" not in buildspec
    assert "No build step required" in buildspec


def test_generate_buildspec_uses_inferred_install_command():
    service = CodeBuildService.__new__(CodeBuildService)

    buildspec = service._generate_buildspec(
        {
            "framework": "vite",
            "build_command": "npm run build",
            "install_command": "npm ci",
            "output_directory": "dist",
            "node_version": "20",
            "requires_build": True,
            "requires_install": True,
        }
    )

    assert "npm ci --legacy-peer-deps || npm ci" in buildspec
    assert "npm install --include=dev --legacy-peer-deps" not in buildspec
