"""
requirements.txt pins exact versions, and the test environment matches them.

The full lock is enforced only inside a virtual environment (the fresh venv
built from requirements.txt before every push). Outside one (the Anaconda
base environment) only the packages declared by this project are checked;
the pulled-in packages are skipped, because Anaconda ships its own versions
of them.
"""

import importlib.metadata
import os
import sys

import pytest

from src.core import paths

DECLARED_HEADER = "# Declared by this project"
IN_VENV = sys.prefix != sys.base_prefix


def _pins() -> dict[str, tuple[str, bool]]:
    """{name: (version, declared)}; declared = listed under DECLARED_HEADER."""
    pins, section = {}, None
    with open(os.path.join(paths.ROOT, "requirements.txt"), encoding="utf-8") as f:
        for raw in f:
            if raw.startswith("#"):
                section = raw.strip()
                continue
            line = raw.split("#")[0].strip()
            if line:
                assert "==" in line, f"unpinned requirement: {line}"
                name, version = line.split("==")
                pins[name.strip()] = (version.strip(), section == DECLARED_HEADER)
    return pins


def test_every_requirement_is_pinned():
    assert len(_pins()) >= 8


def test_declared_section_is_present():
    declared = [n for n, (_, d) in _pins().items() if d]
    assert {"streamlit", "pandas", "numpy", "pyarrow"} <= set(declared)


def test_python_is_3_12():
    assert sys.version_info[:2] == (3, 12)


@pytest.mark.parametrize(
    "name, version, declared",
    sorted((n, v, d) for n, (v, d) in _pins().items()),
)
def test_installed_version_matches_pin(name, version, declared):
    if not declared and not IN_VENV:
        pytest.skip("full lock is only enforced in a fresh venv")
    assert importlib.metadata.version(name) == version
