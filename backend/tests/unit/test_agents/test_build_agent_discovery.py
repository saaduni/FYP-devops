"""
Unit tests for BuildAgent discovery, verification, lint, and port-sync modules.

Covers:
  - RepoManifest dataclass
  - _discover_repo_layout  (P1)
  - _verify_ai_output      (P3)
  - _lint_dockerfile_preflight (P5)
  - _sync_port_with_dockerfile (P6)
  - All framework / entry-point helpers
"""

import json
from pathlib import Path

import pytest

from agents.build_agent import BuildAgent, RepoManifest


# ---------------------------------------------------------------------------
# RepoManifest basics
# ---------------------------------------------------------------------------

def test_repo_manifest_defaults():
    m = RepoManifest()
    assert m.file_tree == {}
    assert m.lock_files == {}
    assert m.entry_points == {}
    assert m.config_files == {}
    assert m.has_dockerfile is False
    assert m.primary_language == "unknown"
    assert m.framework_hint == "unknown"


# ---------------------------------------------------------------------------
# _discover_repo_layout
# ---------------------------------------------------------------------------

class TestDiscoverRepoLayout:
    """Tests for BuildAgent._discover_repo_layout."""

    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_empty_repo(self, agent, tmp_path: Path):
        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.file_tree.get(".") == []
        assert not manifest.has_dockerfile
        assert manifest.primary_language == "unknown"

    def test_go_repo(self, agent, tmp_path: Path):
        (tmp_path / "go.mod").write_text("module github.com/acme/api\ngo 1.23\n\nrequire github.com/gin-gonic/gin v1.9.0\n")
        (tmp_path / "go.sum").write_text("github.com/gin-gonic/gin v1.9.0 h1:abc\n")
        cmd_api = tmp_path / "cmd" / "api"
        cmd_api.mkdir(parents=True)
        (cmd_api / "main.go").write_text("package main\nfunc main() {}\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "go"
        assert manifest.framework_hint == "gin"
        assert "go.sum" in manifest.lock_files
        assert manifest.entry_points.get("go") == "cmd/api/main.go"

    def test_node_repo(self, agent, tmp_path: Path):
        pkg = {"dependencies": {"express": "^4.18.0"}, "main": "server.js"}
        (tmp_path / "package.json").write_text(json.dumps(pkg))
        (tmp_path / "package-lock.json").write_text("{}")
        (tmp_path / "server.js").write_text("const app = require('express')();\n")
        src = tmp_path / "src"
        src.mkdir()
        (src / "routes.js").write_text("module.exports = [];\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "node"
        assert manifest.framework_hint == "express"
        assert "package-lock.json" in manifest.lock_files
        assert manifest.entry_points.get("node") == "server.js"

    def test_python_repo(self, agent, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("fastapi==0.109\nuvicorn\n")
        (tmp_path / "app.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "python"
        assert manifest.framework_hint == "fastapi"
        assert manifest.entry_points.get("python") == "app.py"

    def test_python_repo_main_block(self, agent, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("flask\n")
        src = tmp_path / "src"
        src.mkdir()
        (src / "run.py").write_text("from flask import Flask\napp = Flask(__name__)\nif __name__ == '__main__':\n    app.run()\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "python"
        assert manifest.framework_hint == "flask"
        assert manifest.entry_points.get("python") == "src/run.py"

    def test_rust_repo(self, agent, tmp_path: Path):
        cargo = '[package]\nname = "api"\nversion = "0.1.0"\n\n[[bin]]\nname = "server"\npath = "src/main.rs"\n\n[dependencies]\nactix-web = "4"\n'
        (tmp_path / "Cargo.toml").write_text(cargo)
        (tmp_path / "Cargo.lock").write_text("{}")
        src = tmp_path / "src"
        src.mkdir()
        (src / "main.rs").write_text("fn main() { println!(\"hello\"); }\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "rust"
        assert manifest.framework_hint == "actix"
        assert "Cargo.lock" in manifest.lock_files
        assert manifest.entry_points.get("rust") == "src/main.rs"

    def test_php_repo(self, agent, tmp_path: Path):
        composer = '{"require": {"laravel/framework": "^10.0"}}\n'
        (tmp_path / "composer.json").write_text(composer)
        (tmp_path / "composer.lock").write_text("{}")
        public = tmp_path / "public"
        public.mkdir()
        (public / "index.php").write_text("<?php echo 'hello';\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "php"
        assert manifest.framework_hint == "laravel"
        assert manifest.entry_points.get("php") == "public/index.php"

    def test_ruby_repo(self, agent, tmp_path: Path):
        (tmp_path / "Gemfile").write_text("source 'https://rubygems.org'\ngem 'rails'\n")
        (tmp_path / "Gemfile.lock").write_text("GEM\n  remote: https://rubygems.org/\n")
        (tmp_path / "config.ru").write_text("run Rails.application\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.primary_language == "ruby"
        assert manifest.framework_hint == "rails"
        assert manifest.entry_points.get("ruby") == "config.ru"

    def test_dockerfile_detected(self, agent, tmp_path: Path):
        (tmp_path / "Dockerfile").write_text("FROM node:18-alpine\n")
        (tmp_path / "package.json").write_text('{"name": "app"}\n')
        manifest = agent._discover_repo_layout(str(tmp_path))
        assert manifest.has_dockerfile is True

    def test_depth_two_tree(self, agent, tmp_path: Path):
        (tmp_path / "go.mod").write_text("module x\n")
        internal = tmp_path / "internal" / "db"
        internal.mkdir(parents=True)
        (internal / "postgres.go").write_text("package db\n")

        manifest = agent._discover_repo_layout(str(tmp_path))
        assert "." in manifest.file_tree
        assert "go.mod" in manifest.file_tree["."]
        assert "internal" in manifest.file_tree
        assert "db/" in manifest.file_tree["internal"] or "postgres.go" in manifest.file_tree.get("internal", [])

    def test_config_file_truncation(self, agent, tmp_path: Path):
        big_content = "x" * 6000
        (tmp_path / "package.json").write_text(big_content)
        manifest = agent._discover_repo_layout(str(tmp_path))
        assert len(manifest.config_files["package.json"]) <= 5000


# ---------------------------------------------------------------------------
# Framework detectors
# ---------------------------------------------------------------------------

class TestFrameworkDetectors:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_detect_go_frameworks(self, agent):
        assert agent._detect_go_framework("github.com/gin-gonic/gin") == "gin"
        assert agent._detect_go_framework("github.com/labstack/echo") == "echo"
        assert agent._detect_go_framework("github.com/gofiber/fiber") == "fiber"
        assert agent._detect_go_framework("github.com/go-chi/chi") == "chi"
        assert agent._detect_go_framework("github.com/gorilla/mux") == "gorilla"
        assert agent._detect_go_framework("module example.com/foo") == "go"

    def test_detect_rust_frameworks(self, agent):
        assert agent._detect_rust_framework("actix-web") == "actix"
        assert agent._detect_rust_framework("rocket") == "rocket"
        assert agent._detect_rust_framework("axum") == "axum"
        assert agent._detect_rust_framework("warp") == "warp"
        assert agent._detect_rust_framework("other") == "rust"

    def test_detect_node_frameworks(self, agent):
        assert agent._detect_node_framework(json.dumps({"dependencies": {"next": "13"}})) == "nextjs"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"express": "4"}})) == "express"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"fastify": "4"}})) == "fastify"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"@angular/core": "15"}})) == "angular"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"vue": "3", "vite": "4"}})) == "vue"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"react": "18"}})) == "react"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"astro": "2"}})) == "astro"
        assert agent._detect_node_framework(json.dumps({"dependencies": {"gatsby": "5"}})) == "gatsby"
        assert agent._detect_node_framework('{"dependencies": {}}') == "node"
        assert agent._detect_node_framework("not-json") == "node"

    def test_detect_python_frameworks(self, agent):
        assert agent._detect_python_framework("fastapi\n", "") == "fastapi"
        assert agent._detect_python_framework("flask\n", "") == "flask"
        assert agent._detect_python_framework("django\n", "") == "django"
        assert agent._detect_python_framework("tornado\n", "") == "tornado"
        assert agent._detect_python_framework("requests\n", "") == "python"
        assert agent._detect_python_framework("", '[tool.poetry.dependencies]\nfastapi = "^0.109"') == "fastapi"

    def test_detect_php_frameworks(self, agent):
        assert agent._detect_php_framework('{"require": {"laravel/framework": "^10"}}') == "laravel"
        assert agent._detect_php_framework('{"require": {"symfony/framework-bundle": "^6"}}') == "symfony"
        assert agent._detect_php_framework('{"require": {"slim/slim": "^4"}}') == "slim"
        assert agent._detect_php_framework('{"require": {}}') == "php"
        assert agent._detect_php_framework("not-json") == "php"

    def test_detect_ruby_frameworks(self, agent):
        assert agent._detect_ruby_framework("gem 'rails'") == "rails"
        assert agent._detect_ruby_framework("gem 'sinatra'") == "sinatra"
        assert agent._detect_ruby_framework("gem 'hanami'") == "hanami"
        assert agent._detect_ruby_framework("gem 'rack'") == "ruby"


class TestDeterministicDockerfileModes:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_next_non_static_mode_and_dockerfile(self, agent, tmp_path: Path):
        (tmp_path / "package.json").write_text(json.dumps({
            "dependencies": {"next": "14.2.28", "react": "18", "react-dom": "18"},
            "scripts": {"build": "next build", "start": "next start"},
        }))
        (tmp_path / "next.config.js").write_text("module.exports = { reactStrictMode: true };\n")

        analysis = {
            "framework": "nextjs",
            "isStatic": False,
            "recommendedDeploymentType": "ecs_app",
            "buildCommand": "npm run build",
            "startCommand": "npm start",
            "port": 3000,
        }

        mode = agent._determine_dockerfile_mode("nextjs", analysis, str(tmp_path))
        dockerfile = agent._generate_dockerfile(
            framework="nextjs",
            port=3000,
            build_cmd="npm run build",
            start_cmd="npm start",
            build_dir=str(tmp_path),
            code_analysis=analysis,
        )

        assert mode == "next_server_app"
        assert dockerfile is None  # Template-based generation disabled; AI-first only

    def test_next_non_static_ignores_advisory_out_dir(self, agent, tmp_path: Path):
        (tmp_path / "package.json").write_text(json.dumps({
            "dependencies": {"next": "14.2.28", "react": "18", "react-dom": "18"},
            "scripts": {"build": "next build", "start": "next start"},
        }))
        (tmp_path / "next.config.js").write_text("module.exports = { reactStrictMode: true };\n")

        analysis = {
            "framework": "nextjs",
            "isStatic": False,
            "recommendedDeploymentType": "ecs_app",
            "buildCommand": "npm run build",
            "startCommand": "npm start",
            "outputDirectory": "out",
            "port": 3000,
        }

        mode = agent._determine_dockerfile_mode("nextjs", analysis, str(tmp_path))
        dockerfile = agent._generate_dockerfile(
            framework="nextjs",
            port=3000,
            build_cmd="npm run build",
            start_cmd="npm start",
            build_dir=str(tmp_path),
            code_analysis=analysis,
        )

        assert mode == "next_server_app"
        assert dockerfile is None  # Template-based generation disabled; AI-first only

    def test_next_static_mode_and_dockerfile(self, agent, tmp_path: Path):
        (tmp_path / "package.json").write_text(json.dumps({
            "dependencies": {"next": "14.2.28", "react": "18", "react-dom": "18"},
            "scripts": {"build": "next build"},
        }))
        (tmp_path / "next.config.js").write_text("module.exports = { output: 'export' };\n")

        analysis = {
            "framework": "nextjs",
            "isStatic": True,
            "recommendedDeploymentType": "static_site",
            "buildCommand": "npm run build",
            "outputDirectory": "out",
            "port": 80,
        }

        mode = agent._determine_dockerfile_mode("nextjs", analysis, str(tmp_path))
        dockerfile = agent._generate_dockerfile(
            framework="nextjs",
            port=80,
            build_cmd="npm run build",
            start_cmd="npm start",
            build_dir=str(tmp_path),
            code_analysis=analysis,
        )

        assert mode == "next_static_export"
        assert dockerfile is None  # Template-based generation disabled; AI-first only

    def test_buildspec_push_retries_fail_closed(self, agent):
        buildspec = agent._generate_docker_buildspec(
            repo_uri="123456789012.dkr.ecr.us-east-1.amazonaws.com/example",
            region="us-east-1",
            account_id="123456789012",
        )

        assert 'pushed=0; for i in 1 2 3; do if docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/example:latest; then pushed=1; break; else sleep 10; fi; done; [ "$pushed" -eq 1 ]' in buildspec
        assert 'pushed=0; for i in 1 2 3; do if docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/example:$IMAGE_TAG; then pushed=1; break; else sleep 10; fi; done; [ "$pushed" -eq 1 ]' in buildspec


# ---------------------------------------------------------------------------
# Entry-point finders
# ---------------------------------------------------------------------------

class TestEntryPointFinders:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_find_go_entry_point_shortest_wins(self, agent, tmp_path: Path):
        (tmp_path / "main.go").write_text("package main\n")
        cmd = tmp_path / "cmd" / "server"
        cmd.mkdir(parents=True)
        (cmd / "main.go").write_text("package main\n")
        assert agent._find_go_entry_point(tmp_path) == "main.go"

    def test_find_go_entry_point_nested(self, agent, tmp_path: Path):
        cmd = tmp_path / "cmd" / "api"
        cmd.mkdir(parents=True)
        (cmd / "main.go").write_text("package main\n")
        assert agent._find_go_entry_point(tmp_path) == "cmd/api/main.go"

    def test_find_go_entry_point_no_package_main(self, agent, tmp_path: Path):
        (tmp_path / "lib.go").write_text("package lib\n")
        assert agent._find_go_entry_point(tmp_path) is None

    def test_find_go_ignores_vendor(self, agent, tmp_path: Path):
        vendor = tmp_path / "vendor" / "x"
        vendor.mkdir(parents=True)
        (vendor / "main.go").write_text("package main\n")
        assert agent._find_go_entry_point(tmp_path) is None

    def test_find_rust_entry_point_from_bin(self, agent, tmp_path: Path):
        cargo = '[[bin]]\nname = "server"\npath = "src/main.rs"\n'
        assert agent._find_rust_entry_point(tmp_path, cargo) == "src/main.rs"

    def test_find_rust_entry_point_fallback(self, agent, tmp_path: Path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "main.rs").write_text("fn main() {}\n")
        assert agent._find_rust_entry_point(tmp_path, "") == "src/main.rs"

    def test_find_python_entry_point_predefined(self, agent, tmp_path: Path):
        (tmp_path / "app.py").write_text("from flask import Flask\n")
        assert agent._find_python_entry_point(tmp_path) == "app.py"

    def test_find_python_entry_point_main_block(self, agent, tmp_path: Path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "run.py").write_text("def main(): pass\nif __name__ == '__main__':\n    main()\n")
        assert agent._find_python_entry_point(tmp_path) == "src/run.py"

    def test_find_python_ignores_venv(self, agent, tmp_path: Path):
        venv = tmp_path / "venv"
        venv.mkdir()
        (venv / "app.py").write_text("if __name__ == '__main__': pass\n")
        assert agent._find_python_entry_point(tmp_path) is None

    def test_find_php_entry_point_public(self, agent, tmp_path: Path):
        public = tmp_path / "public"
        public.mkdir()
        (public / "index.php").write_text("<?php\n")
        assert agent._find_php_entry_point(tmp_path) == "public/index.php"

    def test_find_php_entry_point_fallback(self, agent, tmp_path: Path):
        (tmp_path / "index.php").write_text("<?php\n")
        assert agent._find_php_entry_point(tmp_path) == "index.php"

    def test_find_ruby_entry_point_config_ru(self, agent, tmp_path: Path):
        (tmp_path / "config.ru").write_text("run App\n")
        assert agent._find_ruby_entry_point(tmp_path) == "config.ru"

    def test_find_ruby_entry_point_bin_rails(self, agent, tmp_path: Path):
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "rails").write_text("#!/usr/bin/env ruby\n")
        assert agent._find_ruby_entry_point(tmp_path) == "bin/rails"

    def test_find_ruby_entry_point_app_rb(self, agent, tmp_path: Path):
        (tmp_path / "app.rb").write_text("require 'sinatra'\n")
        assert agent._find_ruby_entry_point(tmp_path) == "app.rb"

    def test_find_node_entry_point_from_package_json(self, agent, tmp_path: Path):
        (tmp_path / "server.js").write_text("const app = require('express')();\n")
        pkg = {"main": "server.js"}
        assert agent._find_node_entry_point(tmp_path, pkg) == "server.js"

    def test_find_node_entry_point_fallback(self, agent, tmp_path: Path):
        (tmp_path / "index.js").write_text("console.log('hi');\n")
        assert agent._find_node_entry_point(tmp_path, {}) == "index.js"

    def test_find_node_entry_point_src(self, agent, tmp_path: Path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "server.js").write_text("console.log('hi');\n")
        assert agent._find_node_entry_point(tmp_path, {}) == "src/server.js"

    def test_extract_go_version(self, agent):
        assert agent._extract_go_version("module x\ngo 1.23\n") == "1.23"
        assert agent._extract_go_version("module x\ngo 1.21\n") == "1.21"
        assert agent._extract_go_version("module x\n") == "1.21"


# ---------------------------------------------------------------------------
# _verify_ai_output
# ---------------------------------------------------------------------------

class TestVerifyAiOutput:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    @pytest.fixture
    def manifest(self, tmp_path: Path):
        """Create a manifest with go.mod and main.go in the tree."""
        m = RepoManifest()
        m.file_tree = {
            ".": ["go.mod", "main.go"],
        }
        return m

    def test_valid_dockerfile_passes(self, agent, manifest, tmp_path: Path):
        (tmp_path / "go.mod").write_text("module x\n")
        (tmp_path / "main.go").write_text("package main\n")
        mods = [{"file": "Dockerfile", "content": "FROM golang:1.21\nCOPY go.mod .\nCOPY main.go .\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1
        assert errors == []

    def test_missing_copy_source_rejected(self, agent, manifest, tmp_path: Path):
        (tmp_path / "go.mod").write_text("module x\n")
        mods = [{"file": "Dockerfile", "content": "FROM golang:1.21\nCOPY go.mod go.sum ./\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 0
        assert any("go.sum" in e for e in errors)

    def test_wildcard_copy_allowed(self, agent, manifest, tmp_path: Path):
        mods = [{"file": "Dockerfile", "content": "FROM node:18\nCOPY *.js ./\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1
        assert errors == []

    def test_from_copy_allowed(self, agent, manifest, tmp_path: Path):
        mods = [{"file": "Dockerfile", "content": "FROM node:18 AS builder\nCOPY . .\nFROM alpine\nCOPY --from=builder /app/dist ./\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1
        assert errors == []

    def test_absolute_copy_allowed(self, agent, manifest, tmp_path: Path):
        mods = [{"file": "Dockerfile", "content": "FROM alpine\nCOPY /app/config.yml /etc/\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1
        assert errors == []

    def test_non_dockerfile_passthrough(self, agent, manifest, tmp_path: Path):
        mods = [{"file": "README.md", "content": "# Hello"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1
        assert errors == []

    def test_missing_file_field_skipped(self, agent, manifest, tmp_path: Path):
        mods = [{"content": "FROM alpine\n"}]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 0
        assert errors == []

    def test_multiple_mods_mixed(self, agent, manifest, tmp_path: Path):
        (tmp_path / "go.mod").write_text("module x\n")
        mods = [
            {"file": "Dockerfile", "content": "FROM golang:1.21\nCOPY go.mod ./\nCOPY missing.txt ./\n"},
            {"file": "README.md", "content": "# OK"},
        ]
        valid, errors = agent._verify_ai_output(mods, manifest, str(tmp_path))
        assert len(valid) == 1  # README only
        assert any("missing.txt" in e for e in errors)


# ---------------------------------------------------------------------------
# _lint_dockerfile_preflight
# ---------------------------------------------------------------------------

class TestLintDockerfilePreflight:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_valid_dockerfile(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18-alpine\nCOPY package.json .\nRUN npm install\n")
        (tmp_path / "package.json").write_text("{}\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert errors == []

    def test_missing_dockerfile(self, agent, tmp_path: Path):
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert errors == ["No Dockerfile found"]

    def test_missing_from(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("COPY package.json .\nRUN npm install\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert any("missing FROM" in e for e in errors)

    def test_missing_copy_source(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18-alpine\nCOPY go.sum .\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert any("go.sum" in e and "missing" in e for e in errors)

    def test_dangerous_rm_rf(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM alpine\nRUN rm -rf /\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert any("rm -rf /" in e for e in errors)

    def test_dangerous_chmod(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM alpine\nRUN chmod 777 /\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert any("chmod 777 /" in e for e in errors)

    def test_from_copy_ignored(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18 AS builder\nCOPY . .\nFROM alpine\nCOPY --from=builder /app/dist ./\n")
        m = RepoManifest()
        errors = agent._lint_dockerfile_preflight(str(tmp_path), m)
        assert errors == []


# ---------------------------------------------------------------------------
# _sync_port_with_dockerfile
# ---------------------------------------------------------------------------

class TestSyncPortWithDockerfile:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_sync_expose(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18-alpine\nEXPOSE 8080\nCMD node server.js\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 8080
        assert config["port"] == 8080

    def test_sync_env_port(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18-alpine\nENV PORT=5000\nCMD node server.js\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 5000
        assert config["port"] == 5000

    def test_sync_nginx_listen(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM nginx:alpine\nRUN echo 'server { listen 80; }' > /etc/nginx/conf.d/default.conf\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 80
        assert config["port"] == 80

    def test_no_port_no_change(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM alpine\nCMD echo hello\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 3000
        assert config["port"] == 3000

    def test_no_dockerfile_no_crash(self, agent, tmp_path: Path):
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 3000
        assert config["port"] == 3000

    def test_expose_takes_precedence_over_env(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:18-alpine\nEXPOSE 9090\nENV PORT=5000\nCMD node server.js\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 9090
        assert config["port"] == 9090

    def test_nginx_overrides_when_different(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM nginx:alpine\nEXPOSE 3000\nRUN echo 'server { listen 80; }' > /etc/nginx/conf.d/default.conf\n")
        code_analysis = {"port": 3000}
        config = {"port": 3000}
        agent._sync_port_with_dockerfile(str(tmp_path), code_analysis, config)
        assert code_analysis["port"] == 80
        assert config["port"] == 80


class TestValidateRuntimeContract:
    @pytest.fixture
    def agent(self):
        return BuildAgent()

    def test_rejects_php_fpm_only_runtime(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM php:8.2-fpm\nCMD [\"php-fpm\"]\n")

        with pytest.raises(Exception, match="php-fpm alone"):
            agent._validate_runtime_contract(
                str(tmp_path),
                {"framework": "laravel", "port": 80},
                {"port": 80},
            )

    def test_allows_laravel_http_runtime(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM php:8.2-cli\nCMD php artisan serve --host 0.0.0.0 --port $PORT\n")

        agent._validate_runtime_contract(
            str(tmp_path),
            {"framework": "laravel", "port": 8000},
            {"port": 8000},
        )

    def test_rejects_background_worker_runtime(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM python:3.11-slim\nCMD celery -A app worker\n")

        with pytest.raises(Exception, match="background worker"):
            agent._validate_runtime_contract(
                str(tmp_path),
                {"framework": "fastapi", "port": 8000},
                {"port": 8000},
            )

    def test_rejects_missing_http_entrypoint(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM eclipse-temurin:17-jre\nCOPY app.jar /app.jar\n")

        with pytest.raises(Exception, match="CMD/ENTRYPOINT"):
            agent._validate_runtime_contract(
                str(tmp_path),
                {"framework": "spring", "port": 8080},
                {"port": 8080},
            )

    def test_node_generic_runner_with_valid_start_passes(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:20-alpine\nCMD [\"npm\", \"start\"]\n")
        (tmp_path / "package.json").write_text('{"scripts":{"start":"node index.js"}}')

        agent._validate_runtime_contract(
            str(tmp_path),
            {"framework": "express", "port": 3000},
            {"port": 3000},
        )

    def test_node_generic_runner_with_missing_package_json_fails(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:20-alpine\nCMD [\"npm\", \"start\"]\n")

        with pytest.raises(Exception, match="package.json has no 'start' script"):
            agent._validate_runtime_contract(
                str(tmp_path),
                {"framework": "express", "port": 3000},
                {"port": 3000},
            )

    def test_node_generic_runner_with_invalid_start_fails(self, agent, tmp_path: Path):
        df = tmp_path / "Dockerfile"
        df.write_text("FROM node:20-alpine\nCMD [\"npm\", \"start\"]\n")
        (tmp_path / "package.json").write_text('{"scripts":{"start":"echo hello"}}')

        with pytest.raises(Exception, match="resolves to non-HTTP command"):
            agent._validate_runtime_contract(
                str(tmp_path),
                {"framework": "express", "port": 3000},
                {"port": 3000},
            )

