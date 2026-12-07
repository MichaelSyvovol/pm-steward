import json
from pathlib import Path

from pmlib import board, config, gh, privacy, standard, status

README_SECTION = """## How to work with this board

- Every issue follows the pm-steward standard: Problem, Proposal, Done when, Non-goals, Priority, Size, Source.
- Labels: one type (bug, enhancement, documentation), one area:*, one priority (P1 blocks a release, daily use or other work; P2 current or next milestone; P3 nice to have).
- Size: S one small PR, M one PR across several files, L needs a spec and plan and is split into sub-issues.
- Status: Todo → In Progress (work started) → In Review (PR open, waiting for the owner's merge) → Done (set by GitHub when the issue closes).
- Prune freely: close what you don't want; closed titles are never re-filed.
- Security findings never appear here; they stay in the repository owner's local notes."""

TYPE_LABELS = {"bug": "d73a4a", "enhancement": "a2eeef", "documentation": "0075ca"}
PRIORITY_LABELS = {"P1": "b60205", "P2": "fbca04", "P3": "c5def5"}
AREA_COLOR = "1d76db"
WATCHED_WORKFLOWS = ("Item closed", "Pull request merged")


def _check_scope():
    out = gh.run(["auth", "status"])
    scopes = [ln for ln in out.splitlines() if "Token scopes" in ln]
    if not any("'project'" in ln for ln in scopes):
        raise ValueError("gh token lacks the 'project' scope: run gh auth refresh -s project")


def _labels(repo, areas, out, dry_run):
    wanted = {**TYPE_LABELS, **{f"area:{a}": AREA_COLOR for a in areas}, **PRIORITY_LABELS}
    have = {x["name"].casefold() for x in gh.run_json(["label", "list", "-R", repo, "--limit", "1000", "--json", "name"])}
    for name, color in wanted.items():
        if name.casefold() in have:
            continue
        if dry_run:
            out.append(f"would create label {name}")
            continue
        gh.run(["label", "create", name, "-R", repo, "--color", color])
        out.append(f"created label {name}")


def _milestones(repo, titles, out, dry_run):
    have = {m["title"] for m in gh.run_json(["api", f"repos/{repo}/milestones?state=all&per_page=100"])}
    for t in titles:
        if t in have:
            continue
        if dry_run:
            out.append(f"would create milestone {t}")
            continue
        gh.run(["api", "-X", "POST", f"repos/{repo}/milestones", "-f", f"title={t}"])
        out.append(f"created milestone {t}")


def _link(owner, number, repo, out, created):
    try:
        board.link(owner, number, repo)
    except gh.GhError as e:
        if "already" not in str(e).lower():
            raise
        return
    if created:
        out.append(f"linked project {number} to {repo}")


def _saved_number(root, repo):
    try:
        cfg = config.load(root)
    except config.ConfigError:
        return None
    if cfg["repo"].casefold() != repo.casefold():
        raise ValueError(f"the saved config is for {cfg['repo']}, not {repo}: "
                         "run setup from the target repository's checkout")
    return cfg["project"]["number"]


def _save(root, cfg, out):
    path = Path(root) / config.PATH
    text = json.dumps(cfg, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    out.append(f"config saved {config.save(root, cfg)}")


def run(root, repo, areas, project, title, security_dir, backlog, partner,
        backfill_size, dry_run, snapshot_dir, out=None):
    out = [] if out is None else out
    owner = repo.split("/")[0]
    saved = _saved_number(root, repo)
    project = project or saved
    _check_scope()
    cfg = config.defaults(repo, owner, project or 1, areas)
    cfg.update(security_dir=security_dir, backlog_file=backlog, brainstorm_partner=partner)
    errs = config.validate(cfg)
    if errs:
        raise ValueError("; ".join(errs))

    created = False
    view = board.view(owner, project) if project else None
    if view is not None and "readme" not in view:
        raise ValueError("the project view has no readme field; refusing to overwrite the README")
    merged = board.merge_readme(view["readme"], README_SECTION) if view else None  # fail fast

    _labels(repo, areas, out, dry_run)
    _milestones(repo, cfg["milestones"], out, dry_run)

    if view is None:
        name = title or repo.split("/")[1]
        if dry_run:
            out.append(f"would create project {name}")
        else:
            view = board.create(owner, name)
            merged = board.merge_readme(view.get("readme"), README_SECTION)
            out.append(f"created project {view['number']} {name}")
            created = True
    if view is not None:
        number, pid, url = view["number"], view["id"], view["url"]
        cfg["project"]["number"] = number
        if not dry_run:
            _save(root, cfg, out)  # before other board writes, so a retry reuses this project
        if dry_run:
            f = board.field(owner, number, "Status")
            if f is not None:
                opts = [{**o, "color": "GRAY", "description": ""} for o in f["options"]]
                out.append(f"status options: {status.plan_options(opts)[1]}")
        else:
            _link(owner, number, repo, out, created)
            report = status.ensure(owner, number, snapshot_dir)
            if report["changed"]:
                out.append(f"status options: {report}")
            size_field = board.ensure_size_field(owner, number)
            if backfill_size:
                for it in board.items(owner, number):
                    if it["size"] is not None or not it["number"] or (it["repo"] or "").casefold() != repo.casefold():
                        continue
                    body = gh.run_json(["issue", "view", str(it["number"]), "-R", repo,
                                        "--json", "body"]).get("body") or ""
                    size = standard.size_from_body(body)
                    if size is None:
                        out.append(f"size skipped #{it['number']}")
                        continue
                    board.set_option(pid, it["id"], size_field, size)
                    out.append(f"size set #{it['number']} {size}")
        flows = board.workflows(pid)
        for name in WATCHED_WORKFLOWS:
            if name in flows and not flows[name]:
                out.append(f"warning: workflow '{name}' is disabled; enable it in {url}/workflows")
        if not dry_run:
            if merged != view.get("readme"):
                board.edit(pid, readme=merged)
                out.append("readme updated")
            if not view.get("shortDescription"):
                board.edit(pid, description=f"Work for {repo}, kept by pm-steward.")
                out.append("description set")
        out.append(f'manual: in {url}/workflows, check that "Pull request linked to issue" '
                   "does not move cards past In Review")
    if not privacy.is_ignored(Path(root) / security_dir)[0]:
        out.append(f"manual: add '{security_dir}/' to .gitignore before writing security findings")
    return out
