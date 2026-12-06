import json

import pytest

from pmlib import gh, status


def opt(i, name, color="GRAY"):
    return {"id": i, "name": name, "color": color, "description": ""}


def test_plan_noop_when_standard():
    cur = [opt(f"o{k}", n) for k, n in enumerate(status.STANDARD)]
    out, rep = status.plan_options(cur)
    assert not rep["changed"]
    assert [o["id"] for o in out] == ["o0", "o1", "o2", "o3"]


def test_plan_renames_case_variant_keeps_id():
    cur = [opt("o1", "Todo"), opt("o2", "In progress", "BLUE"), opt("o3", "In Review"), opt("o4", "Done")]
    out, rep = status.plan_options(cur)
    assert out[1] == {"id": "o2", "name": "In Progress", "color": "BLUE", "description": ""}
    assert rep["renamed"] == {"In progress": "In Progress"} and rep["changed"]


def test_plan_adds_in_review_without_id_and_keeps_extra_blocked_last():
    cur = [opt("o1", "Blocked", "RED"), opt("o2", "Todo"), opt("o3", "In Progress"), opt("o4", "Done")]
    out, rep = status.plan_options(cur)
    assert [o["name"] for o in out] == ["Todo", "In Progress", "In Review", "Done", "Blocked"]
    assert "id" not in out[2] and out[2]["color"] == "GRAY"
    assert out[4]["id"] == "o1"
    assert rep["added"] == ["In Review"] and rep["extras"] == ["Blocked"]


class Board:
    def __init__(self, fake, names, statuses, fail_edit=None, fail_update=False):
        self.fail_update = fail_update
        self.opts = [opt(f"o{k}", n) for k, n in enumerate(names)]
        self.items = {f"i{k}": s for k, s in enumerate(statuses)}
        self.edits = 0
        self.updates = 0
        self.n = 100
        fake.on("project", "view", out=json.dumps({"id": "P1"}))
        fake.on("project", "field-list", out=lambda a, i: json.dumps({"fields": [
            {"id": "F1", "name": "Status", "options": [{"id": o["id"], "name": o["name"]} for o in self.opts]}]}))
        fake.on("project", "item-list", out=lambda a, i: json.dumps({"items": [
            {"id": k, "title": k, "status": v, "content": {"number": 1}} for k, v in self.items.items()]}))
        fake.on("api", "graphql", "--input", "-", out=self.graphql)
        fake.on("project", "item-edit", out=(fail_edit if fail_edit else self.edit))

    def graphql(self, args, inp):
        q = json.loads(inp)
        if "updateProjectV2Field" in q["query"]:
            self.updates += 1
            if self.fail_update:
                raise gh.GhError("update refused")
            new = []
            for o in q["variables"]["input"]["singleSelectOptions"]:
                self.n += 1
                new.append({**o, "id": o.get("id") or f"n{self.n}"})
            self.opts = new
            self.items = {k: None for k in self.items}
            return json.dumps({"data": {}})
        return json.dumps({"data": {"node": {"options": self.opts}}})

    def edit(self, args, inp):
        oid = args[args.index("--single-select-option-id") + 1]
        self.items[args[args.index("--id") + 1]] = next(o["name"] for o in self.opts if o["id"] == oid)
        self.edits += 1
        return ""


def test_ensure_restores_lost_statuses(fake_gh, tmp_path):
    b = Board(fake_gh, ["Todo", "In progress", "Done"], ["In progress", "Done", None])
    rep = status.ensure("octo-owner", 7, tmp_path)
    assert b.edits == 2 and rep["restored"] == 2
    assert b.items == {"i0": "In Progress", "i1": "Done", "i2": None}
    snap = json.loads(open(rep["snapshot"], encoding="utf-8").read())
    assert snap["items"]["i0"] == "In progress" and snap["project_id"] == "P1"


def test_ensure_skips_update_when_unchanged(fake_gh, tmp_path):
    b = Board(fake_gh, list(status.STANDARD), ["Todo"])
    assert not status.ensure("octo-owner", 7, tmp_path)["changed"]
    assert b.updates == 0 and list(tmp_path.iterdir()) == []


def test_ensure_raises_with_restore_hint_when_restore_fails(fake_gh, tmp_path):
    Board(fake_gh, ["Todo", "In progress", "Done"], ["Done"], fail_edit=gh.GhError("boom"))
    with pytest.raises(status.StatusError, match=r"python scripts/pm.py restore-status .*\.json"):
        status.ensure("octo-owner", 7, tmp_path)


def test_restore_is_idempotent(fake_gh, tmp_path):
    b = Board(fake_gh, ["Todo", "In progress", "Done"], ["In progress", "Done"])
    snap = tmp_path / "s.json"
    snap.write_text(json.dumps({"owner": "octo-owner", "number": 7, "project_id": "P1",
                                "field_id": "F1", "items": {"i0": "In progress", "i1": "Done"}}))
    b.items = {"i0": None, "i1": None}
    b.opts[1]["name"] = "In Progress"
    assert status.restore(snap) == 2 and b.edits == 2
    assert status.restore(snap) == 0 and b.edits == 2


@pytest.mark.parametrize("old", ["In progress", "InProgress"])
def test_restore_after_failed_update_is_safe_and_idempotent(fake_gh, tmp_path, old):
    b = Board(fake_gh, ["Todo", old, "Done"], [old, "Done"], fail_update=True)
    with pytest.raises(status.StatusError, match="restore-status") as e:
        status.ensure("octo-owner", 7, tmp_path)
    snap = next(tmp_path.iterdir())
    assert str(snap) in str(e.value)
    assert status.restore(snap) == 0 and status.restore(snap) == 0
    assert b.edits == 0
    b.items["i0"] = None
    assert status.restore(snap) == 1 and b.items["i0"] == old


def test_case_duplicate_extra_stays_on_the_extra(fake_gh, tmp_path):
    b = Board(fake_gh, ["Todo", "In Progress", "in progress", "In Review", "Done"],
              ["in progress", "In Progress"])
    status.ensure("octo-owner", 7, tmp_path)
    assert b.items == {"i0": "in progress", "i1": "In Progress"}


@pytest.mark.parametrize("exc", [ValueError("x"), json.JSONDecodeError("bad", "", 0), KeyError("id")])
def test_non_gh_error_after_update_keeps_restore_hint(fake_gh, tmp_path, exc):
    Board(fake_gh, ["Todo", "In progress", "Done"], ["Done"], fail_edit=exc)
    with pytest.raises(status.StatusError, match="restore-status") as e:
        status.ensure("octo-owner", 7, tmp_path)
    assert str(next(tmp_path.iterdir())) in str(e.value)


def test_snapshot_collision_gets_suffix(fake_gh, tmp_path, monkeypatch):
    monkeypatch.setattr(status.time, "time", lambda: 1000.0)
    first = tmp_path / "pm-steward-status-7-1000.json"
    first.write_text("keep")
    Board(fake_gh, ["Todo", "In progress", "Done"], ["Done"])
    rep = status.ensure("octo-owner", 7, tmp_path)
    assert first.read_text() == "keep"
    assert rep["snapshot"].endswith("pm-steward-status-7-1000-2.json")
