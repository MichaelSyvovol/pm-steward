import json
import time
from pathlib import Path

from pmlib import board, gh

STANDARD = ("Todo", "In Progress", "In Review", "Done")

_READ = ("query($id: ID!){ node(id: $id){ ... on ProjectV2SingleSelectField "
         "{ id name options { id name color description } } } }")
_UPDATE = ("mutation($input: UpdateProjectV2FieldInput!){ updateProjectV2Field(input: $input)"
           "{ projectV2Field { ... on ProjectV2SingleSelectField { id options { id name } } } } }")


class StatusError(RuntimeError):
    pass


def _norm(name):
    return name.casefold().replace(" ", "")


_BY_NORM = {_norm(n): n for n in STANDARD}


def _canon(status):
    """Map an old spelling of a standard status to the standard one."""
    return _BY_NORM.get(_norm(status), status) if status else None


def plan_options(current):
    used = set()
    result, renamed, added = [], {}, []
    for std in STANDARD:
        i = next((k for k, o in enumerate(current) if k not in used and _norm(o["name"]) == _norm(std)), None)
        if i is None:
            result.append({"name": std, "color": "GRAY", "description": ""})
            added.append(std)
            continue
        used.add(i)
        o = current[i]
        if o["name"] != std:
            renamed[o["name"]] = std
        result.append({"id": o["id"], "name": std, "color": o["color"],
                       "description": o.get("description") or ""})
    extras = [o for k, o in enumerate(current) if k not in used]
    result += [{"id": o["id"], "name": o["name"], "color": o["color"],
                "description": o.get("description") or ""} for o in extras]
    changed = [o["name"] for o in current] != [o["name"] for o in result]
    return result, {"renamed": renamed, "added": added,
                    "extras": [o["name"] for o in extras], "changed": changed}


def _status_field(owner, number):
    f = board.field(owner, number, "Status")
    if f is None:
        raise ValueError("the board has no Status field")
    return f


def _hint(snapshot):
    return f"python scripts/pm.py restore-status {snapshot}"


def _restore_items(project_id, field, wanted, items):
    n = 0
    for it in items:
        want = _canon(wanted.get(it["id"]))
        if want is not None and it["status"] != want:
            board.set_option(project_id, it["id"], field, want)
            n += 1
    return n


def ensure(owner, number, snapshot_dir):
    project_id = board.view(owner, number)["id"]
    field = _status_field(owner, number)
    node = gh.graphql(_READ, {"id": field["id"]})["node"]
    options, report = plan_options(node["options"])
    if not report["changed"]:
        return report
    before = {i["id"]: i["status"] for i in board.items(owner, number)}
    snap = Path(snapshot_dir) / f"pm-steward-status-{number}-{int(time.time())}.json"
    snap.parent.mkdir(parents=True, exist_ok=True)
    snap.write_text(json.dumps({"owner": owner, "number": number, "project_id": project_id,
                                "field_id": field["id"], "items": before}, indent=2),
                    encoding="utf-8")
    try:
        gh.graphql(_UPDATE, {"input": {"fieldId": field["id"], "singleSelectOptions": options}})
        fresh = _status_field(owner, number)
        restored = _restore_items(project_id, fresh, before, board.items(owner, number))
        bad = [i["id"] for i in board.items(owner, number)
               if before.get(i["id"]) is not None and i["status"] != _canon(before[i["id"]])]
    except gh.GhError as e:
        raise StatusError(f"status update failed ({e}). Restore with: {_hint(snap)}") from e
    if bad:
        raise StatusError(f"{len(bad)} item(s) did not get their status back. Restore with: {_hint(snap)}")
    return {**report, "restored": restored, "snapshot": str(snap)}


def restore(snapshot):
    data = json.loads(Path(snapshot).read_text(encoding="utf-8"))
    owner, number = data["owner"], data["number"]
    field = _status_field(owner, number)
    return _restore_items(data["project_id"], field, data["items"], board.items(owner, number))
