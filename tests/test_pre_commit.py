"""Exercise the contributor hook in isolated SHA-256 repositories without commits."""

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks/pre-commit"
SYNTHETIC = "synthetic = gh" + "p_" + "AbcD1234x" * 4 + "\n"


class Repository:
    def __init__(self, home: Path) -> None:
        self.root = home / "test checkout"
        self.root.mkdir()
        self.bin = home / "bin"
        self.bin.mkdir()
        git = shutil.which("git")
        assert git
        (self.bin / "git").symlink_to(git)
        self.env = {
            "HOME": str(home),
            "PATH": str(self.bin),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CEILING_DIRECTORIES": str(home),
        }
        self.git("init", "-q", "--object-format=sha256")
        self.hook = self.root / ".git/hooks/pre-commit"
        shutil.copy(HOOK, self.hook)
        self.file = self.root / "example.txt"

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            check=check,
            timeout=15,
        )

    def scan(self, error: str = "") -> None:
        result = self.git("hook", "run", "pre-commit", check=False)
        assert result.returncode == (1 if error else 0)
        assert not result.stdout
        assert "private-output" not in result.stderr
        if error:
            assert error in result.stderr
        else:
            assert not result.stderr


@pytest.fixture
def repo() -> Iterator[Repository]:
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".scan-test-") as home:
        yield Repository(Path(home))


@pytest.mark.parametrize("modern", [True, False])
@pytest.mark.parametrize(
    "status,noisy,error",
    [
        (0, False, ""),
        (0, True, "scan incomplete"),
        (23, True, "Possible secret"),
        (1, True, "scan incomplete"),
    ],
)
def test_scanner_contract(
    repo: Repository, modern: bool, status: int, noisy: bool, error: str
) -> None:
    scanner = repo.bin / "gitleaks"
    scanner.write_text("""#!/bin/sh
if [ "$*" = "git --help" ]; then
    echo private-output
    exit "$PROBE_STATUS"
fi
echo "$*" >> calls
if [ "$NOISY" = 1 ]; then
    echo private-output
    echo private-output >&2
fi
exit "$SCAN_STATUS"
""")
    scanner.chmod(0o700)
    repo.env.update(
        PROBE_STATUS="0" if modern else "1",
        NOISY="1" if noisy else "0",
        SCAN_STATUS=str(status),
    )
    repo.scan(error)
    calls = (repo.root / "calls").read_text().splitlines()
    assert len(calls) == 1
    command = "git --pre-commit" if modern else "protect"
    assert (
        calls[0]
        == f"{command} --staged --redact --no-banner --log-level error --exit-code 23"
    )


def test_missing_scanner(repo: Repository) -> None:
    repo.scan("Install Gitleaks")


@pytest.mark.parametrize("missing", [True, False])
def test_one_off_git_failure(repo: Repository, missing: bool) -> None:
    # Invoke the hook directly because Git itself cannot dispatch in these cases.
    tools = repo.root.parent / "tools"
    tools.mkdir()
    scanner = tools / "gitleaks"
    scanner.write_text("#!/bin/sh\necho unexpected > calls\n")
    scanner.chmod(0o700)
    if not missing:
        (tools / "git").symlink_to(repo.bin / "git")
        (repo.root.parent / ".gitconfig").write_text("[invalid\n")
    result = subprocess.run(
        [repo.hook],
        cwd=repo.root,
        env={**repo.env, "PATH": str(tools)},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 1
    assert ("Git must be on PATH" if missing else "Cannot read Git") in result.stderr
    assert not (repo.root / "calls").exists()


@pytest.fixture
def real_scanner(repo: Repository) -> Repository:
    scanner = shutil.which("gitleaks")
    if not scanner:
        pytest.skip("Install Gitleaks v8 to exercise real staged scans")
    (repo.bin / "gitleaks").symlink_to(scanner)
    return repo


def test_staged_content_and_index_selection(real_scanner: Repository) -> None:
    repo = real_scanner
    clean = "ordinary text\n"
    repo.file.write_text(clean)
    repo.git("add", "--", repo.file.name)
    repo.scan()
    repo.file.write_text(SYNTHETIC)
    repo.scan()
    assert repo.file.read_text() == SYNTHETIC
    repo.env["GIT_INDEX_FILE"] = str(repo.root.parent / "alternate index")
    repo.git("add", "--", repo.file.name)
    repo.file.write_text(clean)
    repo.scan("Possible secret")
    assert repo.file.read_text() == clean
    assert repo.git("show", ":example.txt").stdout == SYNTHETIC
    repo.git("add", "--", repo.file.name)
    repo.scan()
    del repo.env["GIT_INDEX_FILE"]
    assert repo.git("show", ":example.txt").stdout == clean


def test_unreadable_index(real_scanner: Repository) -> None:
    bad = real_scanner.root.parent / "invalid index"
    bad.write_text("invalid index contents")
    real_scanner.env["GIT_INDEX_FILE"] = str(bad)
    real_scanner.scan("scan incomplete")


@pytest.mark.parametrize("source", ["environment", "config"])
def test_external_diff(repo: Repository, source: str) -> None:
    for name in ("gitleaks", "external"):
        tool = repo.bin / name
        tool.write_text("#!/bin/sh\necho unexpected >> calls\n")
        tool.chmod(0o700)
    repo.file.write_text(SYNTHETIC)
    repo.git("add", "--", repo.file.name)
    if source == "environment":
        repo.env["GIT_EXTERNAL_DIFF"] = "external"
    else:
        repo.git("config", "diff.external", "external")
    repo.scan("external")
    assert not (repo.root / "calls").exists()
