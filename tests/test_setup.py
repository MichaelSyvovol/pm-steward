import json

import pytest

from pmlib import gh, privacy, setup, status

REPO = "octo-owner/demo"
SCOPES = "github.com\n  - Token scopes: 'gist', 'project', 'read:org', 'repo', 'workflow'"
URL = "https://github.com/users/octo-owner/projects/7"
STD = [{"id": f"o{i}", "name": n, "color": "GRAY", "description": ""}
       for i, n in enumerate(status.STANDARD)]


class World:
    def __init__(self, fake, labels=(), milestones=(), readme="![hero](x.jpg)", desc="",
                 exists=True, workflows=None, items=(), bodies=None, link_error=None):
        self.labels, self.milestones = list(labels), list(milestones)
        self.readme, self.desc, self.exists = readme, desc, exists
        self.workflows = workflows if workflows is not None else {
            "Item closed": True, "Pull request merged": True}
        self.items, self.bodies, self.link_error = list(items), bodies or {}, link_error
        fake.on("auth", "status", out=SCOPES)
        fake.on("label", "list", out=lambda a, i: json.dumps([{"name": n} for n in self.labels]))
        fake.on("label", "create", out=lambda a, i: self.labels.append(a[2]) or "")
        fake.on("api", f"repos/{REPO}/milestones?state=all&per_page=100",
                out=lambda a, i: json.dumps([{"title": t} for t in self.milestones]))
        fake.on("api", "-X", "POST", f"repos/{REPO}/milestones",
                out=lambda a, i: self.milestones.append(a[5][len("title="):]) or "{}")
        fake.on("project", "view", out=lambda a, i: json.dumps(self.view()))
        fake.on("project", "create", out=self.create)
        fake.on("project", "link", out=self.link)
        fake.on("project", "field-list", out=lambda a, i: json.dumps({"fields": [
            {"id": "F1", "name": "Status", "options": [{"id": o["id"], "name": o["name"]} for o in STD]},
            {"id": "F2", "name": "Size", "options": [{"id": f"s{n}", "name": n} for n in "SML"]}]}))
        fake.on("project", "item-list", out=lambda a, i: json.dumps({"items": [
            {"id": it["id"], "title": "t", "status": "Todo", "size": it.get("size"),
             "content": {"number": it["number"], "repository": it.get("repo", REPO)}}
            for it in self.items]}))
        fake.on("project", "item-edit", out=self.item_edit)
        fake.on("issue", "view", out=lambda a, i: json.dumps({"body": self.bodies[int(a[2])]}))
        fake.on("api", "graphql", "--input", "-", out=self.graphql)

    def view(self):
        return {"id": "PVT_1", "number": 7, "title": "demo", "url": URL,
                "readme": self.readme, "shortDescription": self.desc}

    def create(self, a, i):
        self.exists = True
        self.readme = ""
        return json.dumps(self.view())

    def link(self, a, i):
        if self.link_error:
            raise self.link_error
        return ""

    def item_edit(self, a, i):
        self.items[[x["id"] for x in self.items].index(a[3])]["size"] = a[-1]
        return ""

    def graphql(self, a, inp):
        q = json.loads(inp)
        text, v = q["query"], q["variables"]
        if "updateProjectV2(" in text:
            if "readme" in v["input"]:
                self.readme = v["input"]["readme"]
            if "shortDescription" in v["input"]:
                self.desc = v["input"]["shortDescription"]
            return json.dumps({"data": {}})
        if "workflows" in text:
            nodes = [{"name": k, "enabled": e} for k, e in self.workflows.items()]
            return json.dumps({"data": {"node": {"workflows": {"nodes": nodes}}}})
        assert "updateProjectV2Field" not in text, "status should already be standard"
        return json.dumps({"data": {"node": {"options": STD}}})


def args(tmp_path, **kw):
    base = dict(root=tmp_path, repo=REPO, areas=["core", "docs"], project=None, title=None,
                security_dir="docs/security", backlog="docs/backlog.md", partner="codex",
                backfill_size=False, dry_run=False, snapshot_dir=tmp_path / "snap")
    return {**base, **kw}


@pytest.fixture(autouse=True)
def ignored(monkeypatch):
    monkeypatch.setattr(privacy, "is_ignored", lambda p: (True, "ok"))


def mutating(fake):
    bad = []
    for a, _ in fake.calls:
        if a[:2] in (["label", "create"], ["project", "create"], ["project", "link"],
                     ["project", "item-edit"], ["project", "field-create"]) or "POST" in a:
            bad.append(a)
        if a[:2] == ["api", "graphql"]:
            bad.append(a)
    return bad


def test_setup_requires_project_scope(fake_gh, tmp_path):
    World(fake_gh)
    fake_gh.on("auth", "status", out="  - Token scopes: 'gist', 'repo'")
    with pytest.raises(ValueError, match="'project' scope"):
        setup.run(**args(tmp_path))


def test_setup_new_repo_creates_missing_labels_milestones_project_and_saves_config(fake_gh, tmp_path):
    w = World(fake_gh, labels=["bug", "P1"], milestones=["Later"], exists=False)
    out = setup.run(**args(tmp_path, title="Demo board"))
    created = [a[2] for a, _ in fake_gh.calls if a[:2] == ["label", "create"]]
    assert "bug" not in created and "P1" not in created
    assert set(created) == {"enhancement", "documentation", "area:core", "area:docs", "P2", "P3"}
    assert w.milestones == ["Later", "Release polish", "Features"]
    assert "created project 7 Demo board" in out and "readme updated" in out
    assert "description set" in out
    assert "## How to work with this board" in w.readme
    cfg = json.loads((tmp_path / ".github" / "pm-steward.json").read_text(encoding="utf-8"))
    assert cfg["project"] == {"owner": "octo-owner", "number": 7}
    assert f'manual: in {URL}/workflows, check that "Pull request linked to issue" ' \
           "does not move cards past In Review" in out
    create = next(a for a, _ in fake_gh.calls if a[:2] == ["project", "create"])
    assert "Demo board" in create


def test_setup_existing_project_reuses_and_keeps_hero_readme(fake_gh, tmp_path):
    w = World(fake_gh)
    setup.run(**args(tmp_path, project=7))
    assert not any(a[:2] == ["project", "create"] for a, _ in fake_gh.calls)
    assert w.readme.startswith("![hero](x.jpg)") and "pm-steward:start" in w.readme
    assert w.desc == f"Work for {REPO}, kept by pm-steward."


def test_setup_broken_readme_marker_fails_before_any_mutation(fake_gh, tmp_path):
    World(fake_gh, readme="<!-- pm-steward:start -->")
    with pytest.raises(ValueError, match="marker"):
        setup.run(**args(tmp_path, project=7))
    assert mutating(fake_gh) == []


def test_setup_dry_run_makes_no_mutations(fake_gh, tmp_path):
    World(fake_gh, exists=False)
    out = setup.run(**args(tmp_path, dry_run=True))
    assert any(ln.startswith("would create label") for ln in out)
    assert "would create project demo" in out
    assert mutating(fake_gh) == []
    assert not (tmp_path / ".github").exists()
    w = World(fake_gh)
    out = setup.run(**args(tmp_path, project=7, dry_run=True))
    assert any(ln.startswith("status options:") for ln in out)
    assert not [a for a in mutating(fake_gh) if a[:2] != ["api", "graphql"]]
    gql = [json.loads(i)["query"] for a, i in fake_gh.calls if a[:2] == ["api", "graphql"]]
    assert not any("mutation" in q for q in gql) and w.readme == "![hero](x.jpg)"


def test_setup_backfill_size_sets_and_skips(fake_gh, tmp_path):
    items = [{"id": "i1", "number": 1}, {"id": "i2", "number": 2},
             {"id": "i3", "number": 3, "size": "M"}, {"id": "i4", "number": 4, "repo": "x/y"}]
    bodies = {1: "## Size\n\nL\n", 2: "no size here"}
    w = World(fake_gh, items=items, bodies=bodies)
    out = setup.run(**args(tmp_path, project=7, backfill_size=True))
    assert "size set #1 L" in out and "size skipped #2" in out
    assert not any("#3" in ln or "#4" in ln for ln in out)
    assert w.items[0]["size"] == "sL"


def test_setup_warns_on_disabled_workflows(fake_gh, tmp_path):
    World(fake_gh, workflows={"Item closed": False, "Pull request merged": True})
    out = setup.run(**args(tmp_path, project=7))
    assert f"warning: workflow 'Item closed' is disabled; enable it in {URL}/workflows" in out
    assert not any("Pull request merged'" in ln for ln in out)


def test_setup_prints_gitignore_manual_step_when_not_ignored(fake_gh, tmp_path, monkeypatch):
    World(fake_gh)
    monkeypatch.setattr(privacy, "is_ignored", lambda p: (False, "no"))
    out = setup.run(**args(tmp_path, project=7))
    assert "manual: add 'docs/security/' to .gitignore before writing security findings" in out


def test_setup_link_already_linked_is_fine_other_errors_raise(fake_gh, tmp_path):
    World(fake_gh, link_error=gh.GhError("Project is Already linked"))
    out = setup.run(**args(tmp_path, project=7))
    assert not any(ln.startswith("linked") for ln in out)
    World(fake_gh, link_error=gh.GhError("boom"))
    with pytest.raises(gh.GhError, match="boom"):
        setup.run(**args(tmp_path, project=7))


def test_setup_rerun_is_idempotent(fake_gh, tmp_path):
    World(fake_gh, exists=False)
    setup.run(**args(tmp_path))
    n = len(fake_gh.calls)
    out = setup.run(**args(tmp_path))
    again = fake_gh.calls[n:]
    assert not [a for a, _ in again if a[:2] in (["label", "create"], ["project", "create"])
                or "POST" in a]
    assert not [i for a, i in again if a[:2] == ["api", "graphql"] and "updateProjectV2(" in i]
    assert out and all(ln.startswith(("warning:", "manual:")) for ln in out)


def test_setup_failure_after_create_keeps_config_and_retry_reuses_project(fake_gh, tmp_path):
    World(fake_gh, exists=False, link_error=gh.GhError("boom"))
    lines = []
    with pytest.raises(gh.GhError, match="boom"):
        setup.run(**args(tmp_path), out=lines)
    cfg = json.loads((tmp_path / ".github" / "pm-steward.json").read_text(encoding="utf-8"))
    assert cfg["project"]["number"] == 7
    assert any(ln.startswith("created project 7") for ln in lines)
    World(fake_gh)
    n = len(fake_gh.calls)
    setup.run(**args(tmp_path))
    assert not any(a[:2] == ["project", "create"] for a, _ in fake_gh.calls[n:])

def test_setup_refuses_when_saved_config_belongs_to_another_repo(fake_gh, tmp_path):
    from pmlib import config
    config.save(tmp_path, config.defaults("octo-owner/other", "octo-owner", 3, ["core"]))
    with pytest.raises(ValueError, match="checkout"):
        setup.run(**args(tmp_path))
    assert fake_gh.calls == []


def test_setup_saved_config_repo_match_is_case_insensitive(fake_gh, tmp_path):
    from pmlib import config
    config.save(tmp_path, config.defaults("Octo-Owner/Demo", "octo-owner", 7, ["core"]))
    World(fake_gh)
    setup.run(**args(tmp_path))
    assert not any(a[:2] == ["project", "create"] for a, _ in fake_gh.calls)


def test_setup_backfill_matches_card_repo_case_insensitively(fake_gh, tmp_path):
    w = World(fake_gh, items=[{"id": "i1", "number": 1, "repo": "Octo-Owner/Demo"}],
              bodies={1: "## Size\n\nL\n"})
    out = setup.run(**args(tmp_path, project=7, backfill_size=True))
    assert "size set #1 L" in out and w.items[0]["size"] == "sL"


def test_setup_missing_readme_key_fails_before_any_mutation(fake_gh, tmp_path):
    World(fake_gh)
    fake_gh.on("project", "view", out=json.dumps({"id": "PVT_1", "number": 7, "url": URL}))
    with pytest.raises(ValueError, match="readme"):
        setup.run(**args(tmp_path, project=7))
    assert mutating(fake_gh) == []


def test_setup_empty_readme_is_merged(fake_gh, tmp_path):
    w = World(fake_gh, readme="")
    setup.run(**args(tmp_path, project=7))
    assert "pm-steward:start" in w.readme


def test_setup_label_match_is_case_insensitive(fake_gh, tmp_path):
    World(fake_gh, labels=["Bug", "p1"])
    setup.run(**args(tmp_path, project=7))
    created = [a[2] for a, _ in fake_gh.calls if a[:2] == ["label", "create"]]
    assert "bug" not in created and "P1" not in created and "enhancement" in created
