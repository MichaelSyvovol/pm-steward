import subprocess
from pathlib import Path

PROBE = ".pm-steward-probe"


def _git(args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")


def is_ignored(path):
    path = Path(path).resolve()
    start = path
    while not start.exists():
        start = start.parent
    try:
        top = _git(["-C", str(start), "rev-parse", "--show-toplevel"])
    except FileNotFoundError:
        return False, "git not found"
    if top.returncode != 0:
        return False, "not inside a git repository"
    top_dir = Path(top.stdout.strip()).resolve()
    try:
        rel = path.relative_to(top_dir)
    except ValueError:
        return False, "not inside a git repository"
    probe = (rel / PROBE).as_posix()
    p = _git(["-C", str(top_dir), "check-ignore", "-q", probe])
    if p.returncode == 0:
        return True, f"{rel.as_posix()}/ is ignored"
    if p.returncode == 1:
        return False, f"add this line to .gitignore: {rel.as_posix()}/"
    return False, (p.stderr or "git check-ignore failed").strip()
