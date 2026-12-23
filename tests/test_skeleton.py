"""Guards for the project skeleton."""

import re
import tomllib
from pathlib import Path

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
