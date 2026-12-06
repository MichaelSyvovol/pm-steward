import shutil
import subprocess

import pytest

from pmlib import privacy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _repo(tmp_path, ignore=""):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text(ignore, encoding="utf-8")
    return tmp_path


def test_ignored_dir_not_existing_yet(tmp_path):
    root = _repo(tmp_path, "docs/security/\n")
    ok, _ = privacy.is_ignored(root / "docs" / "security")
    assert ok is True
    assert not (root / "docs").exists()


def test_not_ignored_gives_gitignore_line(tmp_path):
    root = _repo(tmp_path)
    ok, msg = privacy.is_ignored(root / "docs" / "security")
    assert ok is False
    assert msg.endswith("docs/security/")
    assert msg.startswith("add this line to .gitignore: ")


def test_outside_repo(tmp_path):
    ok, msg = privacy.is_ignored(tmp_path / "nope")
    assert (ok, msg) == (False, "not inside a git repository")
