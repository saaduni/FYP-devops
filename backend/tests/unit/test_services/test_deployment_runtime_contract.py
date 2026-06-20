from pathlib import Path

from backend.api.core.services.deployment_runtime_contract import (
    build_runtime_contract,
    validate_contract,
    validate_dockerfile_for_contract,
)


def test_nextjs_ecs_with_out_directory_stays_server_runtime(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"dependencies":{"next":"14.0.0"}}')
    (tmp_path / "next.config.js").write_text("module.exports = {};")

    contract = build_runtime_contract(
        {
            "framework": "Next.js",
            "recommendedDeploymentType": "ecs_app",
            "outputDirectory": "out",
            "port": 3000,
        },
        build_dir=tmp_path,
    )

    assert contract.deployment_target == "ecs_app"
    assert contract.container_mode == "next_server_app"
    assert validate_contract(contract) == []


def test_nextjs_static_export_requires_explicit_static_signal(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"dependencies":{"next":"14.0.0"}}')
    (tmp_path / "next.config.js").write_text("module.exports = { output: 'export' };")

    contract = build_runtime_contract(
        {
            "framework": "Next.js",
            "recommendedDeploymentType": "static_site",
            "port": 3000,
        },
        build_dir=tmp_path,
    )

    assert contract.container_mode == "next_static_export"
    assert validate_contract(contract) == []


def test_server_nextjs_rejects_nginx_out_dockerfile(tmp_path: Path):
    contract = build_runtime_contract(
        {
            "framework": "Next.js",
            "recommendedDeploymentType": "ecs_app",
            "port": 3000,
        },
        build_dir=tmp_path,
    )
    dockerfile = """
    FROM node:20-alpine AS builder
    RUN npm run build
    FROM nginx:alpine
    COPY --from=builder /app/out /usr/share/nginx/html
    """

    errors = validate_dockerfile_for_contract(dockerfile, contract)

    assert any("static nginx/out" in error for error in errors)


def test_static_site_rejects_python_server_contract():
    contract = build_runtime_contract(
        {
            "framework": "FastAPI",
            "recommendedDeploymentType": "static_site",
            "port": 8000,
        }
    )

    errors = validate_contract(contract)

    assert any("static_site target requires" in error for error in errors)


def test_ec2_and_lambda_targets_fail_closed_until_real_build_paths_exist():
    ec2_contract = build_runtime_contract(
        {"framework": "FastAPI", "recommendedDeploymentType": "ec2_app", "port": 8000}
    )
    lambda_contract = build_runtime_contract(
        {"framework": "FastAPI", "recommendedDeploymentType": "lambda_api", "port": 8000}
    )

    assert any("not production-ready" in error for error in validate_contract(ec2_contract))
    assert any("not production-ready" in error for error in validate_contract(lambda_contract))


def test_nextjs_server_with_valid_package_json_start_passes(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"scripts":{"start":"next start"}}')
    contract = build_runtime_contract(
        {
            "framework": "Next.js",
            "recommendedDeploymentType": "ecs_app",
            "port": 3000,
        },
        build_dir=tmp_path,
    )
    # The Dockerfile runs npm run start, which resolves to next start via package.json!
    dockerfile = """
    FROM node:20-alpine
    CMD ["npm", "run", "start"]
    """
    errors = validate_dockerfile_for_contract(dockerfile, contract, build_dir=tmp_path)
    assert errors == []


def test_nextjs_server_with_invalid_package_json_start_fails(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"scripts":{"start":"echo not-next"}}')
    contract = build_runtime_contract(
        {
            "framework": "Next.js",
            "recommendedDeploymentType": "ecs_app",
            "port": 3000,
        },
        build_dir=tmp_path,
    )
    # The Dockerfile runs npm run start, but scripts.start is not next start!
    dockerfile = """
    FROM node:20-alpine
    CMD ["npm", "run", "start"]
    """
    errors = validate_dockerfile_for_contract(dockerfile, contract, build_dir=tmp_path)
    assert any("must start a Next runtime" in error for error in errors)

