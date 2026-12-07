import json
import re
from pathlib import Path

PATH = Path(".github/pm-steward.json")
PARTNERS = ("codex", "agy", "none")
AREA_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


class ConfigError(ValueError):
    pass


def defaults(repo, owner, number, areas):
    return {
        "repo": repo,
        "project": {"owner": owner, "number": number},
        "areas": list(areas),
        "milestones": ["Release polish", "Features", "Later"],
        "security_dir": "docs/security",
        "backlog_file": "docs/backlog.md",
        "brainstorm_partner": "codex",
    }


def _relative(p):
    if not isinstance(p, str) or not p:
        return False
    if p[0] in "/\\" or re.match(r"^[A-Za-z]:", p):
        return False
    return ".." not in re.split(r"[/\\]", p)


def validate(cfg):
    errs = []
    repo = cfg.get("repo")
    if not isinstance(repo, str) or not re.fullmatch(r"[^/\s]+/[^/\s]+", repo):
        errs.append("repo must be 'owner/name'")
    proj = cfg.get("project")
    if (
        not isinstance(proj, dict)
        or not isinstance(proj.get("owner"), str)
        or not proj["owner"]
        or type(proj.get("number")) is not int
        or proj["number"] < 1
    ):
        errs.append("project must be {owner: str, number: int >= 1}")
    areas = cfg.get("areas")
    if (
        not isinstance(areas, list)
        or not 1 <= len(areas) <= 6
        or not all(isinstance(a, str) and AREA_RE.fullmatch(a) for a in areas)
    ):
        errs.append("areas must be 1-6 items matching ^[a-z0-9][a-z0-9-]*$")
    ms = cfg.get("milestones")
    if not isinstance(ms, list) or not ms or not all(isinstance(m, str) and m for m in ms):
        errs.append("milestones must be a non-empty list of strings")
    for key in ("security_dir", "backlog_file"):
        if not _relative(cfg.get(key)):
            errs.append(f"{key} must be a relative path without '..'")
    if cfg.get("brainstorm_partner") not in PARTNERS:
        errs.append("brainstorm_partner must be one of: " + ", ".join(PARTNERS))
    return errs


def load(root):
    path = Path(root) / PATH
    if not path.exists():
        raise ConfigError(f"run setup first: {path} not found")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ConfigError(f"{path} is not valid JSON: {e}")
    if not isinstance(cfg, dict):
        raise ConfigError(f"{path} must hold a JSON object")
    errs = validate(cfg)
    if errs:
        raise ConfigError("; ".join(errs))
    return cfg


def save(root, cfg):
    path = Path(root) / PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return path
