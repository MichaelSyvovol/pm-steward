import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pmlib import filing, privacy  # noqa: E402
from pmlib.config import ConfigError  # noqa: E402
from pmlib.gh import GhError  # noqa: E402
from pmlib.status import StatusError  # noqa: E402


def repo_root():
    try:
        p = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        raise ValueError("not inside a git repository")
    if p.returncode != 0:
        raise ValueError("not inside a git repository")
    return Path(p.stdout.strip())


def _check_private(args):
    ok, msg = privacy.is_ignored(Path(args.path))
    print(msg)
    return 0 if ok else 1


def _not_implemented(args):
    print("not implemented", file=sys.stderr)
    return 2


def _file(args):
    data = json.loads(Path(args.issues_json).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("the issues file must hold a JSON list of items")
    lines = []
    try:
        filing.file_items(repo_root(), data, args.dry_run, out=lines)
    finally:
        if lines:
            print("\n".join(lines))
    return 0


def _move(args):
    print(filing.move(repo_root(), args.number, args.status))
    return 0


def _add_source(args):
    print(filing.add_source(repo_root(), args.number, args.source, args.date))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="pm")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("setup")
    p.add_argument("--repo")
    p.add_argument("--areas", required=True)
    p.add_argument("--project", type=int)
    p.add_argument("--title")
    p.add_argument("--security-dir")
    p.add_argument("--backlog")
    p.add_argument("--partner")
    p.add_argument("--backfill-size", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=_not_implemented)

    p = sub.add_parser("file")
    p.add_argument("issues_json")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=_file)

    p = sub.add_parser("move")
    p.add_argument("number", type=int)
    p.add_argument("--status", required=True)
    p.set_defaults(func=_move)

    p = sub.add_parser("add-source")
    p.add_argument("number", type=int)
    p.add_argument("--source", required=True)
    p.add_argument("--date", required=True)
    p.set_defaults(func=_add_source)

    p = sub.add_parser("restore-status")
    p.add_argument("snapshot")
    p.set_defaults(func=_not_implemented)

    p = sub.add_parser("check-private")
    p.add_argument("path")
    p.set_defaults(func=lambda a: _check_private(a))
    return ap


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (GhError, ConfigError, ValueError, StatusError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
