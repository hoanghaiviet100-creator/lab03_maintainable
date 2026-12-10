"""Lab 9 regression tests for Docker, Compose, and CI configuration.

These tests intentionally inspect repository configuration without requiring Docker.
Each test maps to an acceptance criterion in issue #75.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def read_repo_file(relative_path: str) -> str:
    """Read a UTF-8 file from the repository root."""
    return (ROOT / relative_path).read_text(encoding="utf-8")


def active_lines(text: str) -> list[str]:
    """Return non-empty, non-comment configuration lines."""
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def parse_yaml(relative_path: str):
    """Parse YAML while preserving YAML 1.2-like strings such as the CI key 'on'."""
    return yaml.load(read_repo_file(relative_path), Loader=yaml.BaseLoader)


def test_lab9_self_check_passes():
    """The official Lab 9 checker must report no remaining fixes."""
    result = subprocess.run(
        [sys.executable, "scripts/check_lab9.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "0 to fix" in output


def test_hello_dockerfile_uses_expected_base_and_copy_order():
    """The warm-up image should install dependencies before copying application code."""
    dockerfile = read_repo_file("lab09/practice/hello-docker/Dockerfile")
    lines = active_lines(dockerfile)

    assert re.search(r"^FROM\s+python:3\.12-slim\s*$", dockerfile, re.MULTILINE)

    requirements_copy = next(
        (index for index, line in enumerate(lines) if line.startswith("COPY requirements.txt")),
        None,
    )
    app_copy = next(
        (index for index, line in enumerate(lines) if line.startswith("COPY hello_api.py")),
        None,
    )
    assert requirements_copy is not None
    assert app_copy is not None
    assert requirements_copy < app_copy

    cmd_line = next((line for line in lines if line.startswith("CMD ")), None)
    assert cmd_line is not None
    command = json.loads(cmd_line.removeprefix("CMD ").strip())
    assert "--host" in command
    assert command[command.index("--host") + 1] == "0.0.0.0"
    assert "--port" in command
    assert command[command.index("--port") + 1] == "8000"


@pytest.mark.parametrize("dockerfile_path", ["Dockerfile", "Dockerfile.ui"])
def test_application_images_run_as_non_root_without_hardcoded_secrets(dockerfile_path):
    """Both application images must use appuser and contain no literal secret assignments."""
    dockerfile = read_repo_file(dockerfile_path)
    lines = active_lines(dockerfile)

    assert any(re.fullmatch(r"USER\s+appuser", line) for line in lines)
    assert not re.search(
        r"\b(?:API_KEY|SECRET|PASSWORD)\b\s*=\s*(?!\s*(?:$|#))\S+",
        "\n".join(lines),
        flags=re.IGNORECASE,
    )


def test_api_dockerfile_installs_dependencies_before_source_and_has_healthcheck():
    """The API image should preserve layer caching and define a health probe."""
    dockerfile = read_repo_file("Dockerfile")
    lines = active_lines(dockerfile)

    requirements_copy = next(
        (index for index, line in enumerate(lines) if line.startswith("COPY requirements.txt")),
        None,
    )
    install = next(
        (
            index
            for index, line in enumerate(lines)
            if line.startswith("RUN ")
            and "pip install --no-cache-dir -r requirements.txt" in line
        ),
        None,
    )
    source_copy = next(
        (index for index, line in enumerate(lines) if line.startswith("COPY src/")),
        None,
    )

    assert requirements_copy is not None
    assert install is not None
    assert source_copy is not None
    assert requirements_copy < install < source_copy
    assert any(line.startswith("HEALTHCHECK ") for line in lines)


def test_dockerignore_excludes_required_local_and_test_files():
    """Sensitive local files, virtual environments, databases, and tests stay out of images."""
    patterns = {
        line.rstrip("/")
        for line in active_lines(read_repo_file(".dockerignore"))
    }

    assert ".env" in patterns
    assert ".venv" in patterns
    assert ".git" in patterns
    assert "*.db" in patterns
    assert "tests" in patterns


def test_compose_defines_api_ui_health_and_persistent_data():
    """Compose services must be wired through service health and a named data volume."""
    compose = parse_yaml("compose.yaml")
    services = compose["services"]

    assert "api" in services
    assert "ui" in services

    api = services["api"]
    assert api["env_file"] == ".env"
    assert "healthcheck" in api
    assert api["volumes"] is not None
    assert any(
        isinstance(volume, str) and volume.split(":", maxsplit=1)[0] == "assistant-data"
        for volume in api["volumes"]
    )
    assert "assistant-data" in compose["volumes"]

    ui = services["ui"]
    assert ui["environment"]["ASSISTANT_API_URL"] == "http://api:8000"
    assert ui["depends_on"]["api"]["condition"] == "service_healthy"


def test_ci_workflow_runs_required_checks_on_pull_requests():
    """Pull requests must run all quality gates before Docker image builds."""
    workflow = parse_yaml(".github/workflows/ci.yml")

    assert "pull_request" in workflow["on"]
    jobs = workflow["jobs"]
    assert "test" in jobs
    assert "docker" in jobs

    test_commands = "\n".join(
        step.get("run", "")
        for step in jobs["test"]["steps"]
    )
    for required_command in (
        "ruff check",
        "pytest",
        "redteam",
        "eval",
        "check_lab9",
    ):
        assert required_command in test_commands

    docker_job = jobs["docker"]
    assert docker_job["needs"] == "test"
    docker_commands = "\n".join(
        step.get("run", "")
        for step in docker_job["steps"]
    )
    assert "docker build" in docker_commands
