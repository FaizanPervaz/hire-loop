"""Guards for the project skeleton."""

import re
import subprocess
import tomllib
from pathlib import Path

import pytest

import hireloop

ROOT = Path(__file__).resolve().parents[1]


def _playwright_pin() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = [d.split("==")[1] for d in project["dependencies"] if d.startswith("playwright==")]
    assert len(pins) == 1, "playwright must be pinned exactly once with =="
    return pins[0]


def test_package_has_a_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", hireloop.__version__)


def test_docker_image_matches_the_pinned_playwright():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    tags = re.findall(r"^FROM mcr\.microsoft\.com/playwright/python:v([\d.]+)-noble$", dockerfile, re.M)
    assert tags == [_playwright_pin()]


@pytest.mark.parametrize("path", ["profiles/test.json", "profiles/resume.pdf"])
def test_committed_profile_folder_is_not_ignored(path):
    assert not _git_ignores(path), f"{path} belongs in the repo"
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert "profiles" not in {line.strip("/") for line in dockerignore}


@pytest.mark.parametrize("path", [".venv/x", "browser-profiles/a", "chrome-profile/a", ".env"])
def test_local_state_and_secrets_stay_ignored(path):
    assert _git_ignores(path), f"{path} must never be committed"


def _git_ignores(path: str) -> bool:
    code = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT).returncode
    assert code in (0, 1), f"git check-ignore failed with {code}"
    return code == 0


@pytest.mark.parametrize("path", ["profiles/me.json", "profiles/real-cv.pdf"])
def test_a_real_applicant_profile_can_never_be_committed(path):
    assert _git_ignores(path)


def test_the_docker_image_gets_only_the_fictional_profile():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert [line for line in lines if "profiles/" in line] == [
        "profiles/*", "!profiles/test.json", "!profiles/resume.pdf"]
    assert "COPY profiles ./profiles" in (ROOT / "Dockerfile").read_text(encoding="utf-8")
