import pytest

from agents.build_agent import BuildAgent
from api.core.services.component_path import (
    choose_existing_component_path,
    normalize_component_path,
    resolve_component_dir,
)
from api.core.services.deployment_artifact_contract import build_contract_from_success
from api.core.services.env_var_classifier import classify_changed_vars


def test_component_path_root_sentinels_resolve_to_repo_root(tmp_path):
    for raw in ("", ".", "/", "\\"):
        assert normalize_component_path(raw) == ""
        assert resolve_component_dir(tmp_path, raw) == tmp_path.resolve()


def test_component_path_rejects_traversal(tmp_path):
    with pytest.raises(ValueError):
        normalize_component_path("../outside")


def test_nonexistent_stored_path_falls_back_to_contract_path(tmp_path):
    (tmp_path / "app").mkdir()
    selected, source = choose_existing_component_path(
        tmp_path,
        stored_path="frontend-nextjs",
        contract_path="app",
    )
    assert selected == "app"
    assert source == "contract"


def test_classifier_uses_build_arg_contract_for_runtime_only_vars():
    result = classify_changed_vars(
        ["APP_NAME", "LOG_LEVEL"],
        deployment_type="ecs_app",
        build_arg_var_names=["APP_NAME"],
    )
    assert result["build_time_changed"] == ["APP_NAME"]
    assert result["runtime_changed"] == ["LOG_LEVEL"]
    assert result["any_build_time"] is True


def test_immutable_env_buildspec_does_not_push_latest_or_commit_tag():
    buildspec = BuildAgent()._generate_docker_buildspec(
        repo_uri="123456789012.dkr.ecr.us-east-1.amazonaws.com/app",
        region="us-east-1",
        account_id="123456789012",
        env_vars=[{"key": "APP_NAME", "value": "Demo", "is_secret": False}],
        app_id=None,
        immutable_only=True,
    )
    assert (
        "docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/app:$IMAGE_TAG"
        in buildspec
    )
    assert (
        "docker push 123456789012.dkr.ecr.us-east-1.amazonaws.com/app:latest"
        not in buildspec
    )
    assert (
        "docker tag 123456789012.dkr.ecr.us-east-1.amazonaws.com/app:latest"
        not in buildspec
    )


def test_artifact_contract_normalizes_root_component_and_captures_image():
    contract = build_contract_from_success(
        deployment_id="dep-1",
        app_id="app-1",
        deployment={"deployment_type": "ecs_app", "branch": "main"},
        app_data={
            "environment_variables": [{"key": "DATABASE_URL", "is_secret": True}]
        },
        build_result={
            "commit_hash": "abcdef123456",
            "component_path": "/",
            "image_uri": "repo:deploy-dep-1",
            "image_digest": "sha256:abc",
            "image_tag": "deploy-dep-1",
            "task_definition_arn": "arn:task",
            "build_arg_var_names": ["APP_NAME"],
        },
        code_analysis={"framework": "nextjs", "port": 3000},
        url="http://example.test",
    )
    assert contract["component_path"] == ""
    assert contract["image_uri"] == "repo:deploy-dep-1"
    assert contract["image_digest"] == "sha256:abc"
    assert contract["build_arg_var_names"] == ["APP_NAME"]
    assert contract["runtime_env_var_names"] == ["DATABASE_URL"]
