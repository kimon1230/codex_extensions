"""Shared test environment and CLI discovery."""

import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def caller_index() -> Iterator[None]:
    """Simulate a caller using a separate Git index, as in a pre-commit hook."""
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(dir=root, prefix=".caller-") as tmp:
        index = Path(tmp) / "index"
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("GIT_INDEX_FILE", str(index))
            yield
        assert not index.exists(), "A fixture wrote to the caller's Git index"


@pytest.fixture(scope="session", autouse=True)
def cli_path():
    if shutil.which("codex"):
        yield
        return
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    version = os.environ.get("CODEX_VERSION", "")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        pytest.fail("Run the tests with the Codex CLI on PATH.")
    releases = home / "packages/standalone/releases"
    matches = list(releases.glob(f"{version}-*/bin/codex"))
    if len(matches) != 1:
        pytest.fail("Provide the desired Codex CLI on PATH.")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PATH", str(matches[0].parent), prepend=os.pathsep)
        yield
