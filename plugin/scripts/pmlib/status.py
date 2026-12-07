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


def _resolve(status, names):
    """Name of the board option this status lives on: exact spelling wins, else the standard one."""
    if status is None or status in names:
        return status
    std = _BY_NORM.get(_norm(status))
    return std if std in names else status


def plan_options(current):
    used = set()
    result, renamed, added = [], {}, []
    for std in STANDARD:
        i = next((k for m in (lambda o: o["name"] == std, lambda o: _norm(o["name"]) == _norm(std))
              for k, o in enumerate(current) if k not in used and m(o)), None)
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
    return f'python "{Path(__file__).resolve().parent.parent / "pm.py"}" restore-status "{snapshot}"'


def _restore_items(project_id, field, wanted, items):
    names = {o["name"] for o in field["options"]}
    n = 0
    for it in items:
        want = _resolve(wanted.get(it["id"]), names)
        if want is not None and it["status"] != want:
            one = {**field, "options": [o for o in field["options"] if o["name"] == want]}
            board.set_option(project_id, it["id"], one, want)
            n += 1
    return n


def _snapshot_path(directory, number):
    base = f"pm-steward-status-{number}-{int(time.time())}"
    for k in range(1, 1000):
        path = Path(directory) / (f"{base}.json" if k == 1 else f"{base}-{k}.json")
        if not path.exists():
            return path
    raise StatusError("could not pick a snapshot file name")


def ensure(owner, number, snapshot_dir):
    project_id = board.view(owner, number)["id"]
    field = _status_field(owner, number)
    node = gh.graphql(_READ, {"id": field["id"]})["node"]
    options, report = plan_options(node["options"])
    if not report["changed"]:
        return report
    before = {i["id"]: i["status"] for i in board.items(owner, number)}
    Path(snapshot_dir).mkdir(parents=True, exist_ok=True)
    body = json.dumps({"owner": owner, "number": number, "project_id": project_id,
                       "field_id": field["id"], "items": before}, indent=2)
    while True:  # "x" fails instead of overwriting a snapshot from the same second
        snap = _snapshot_path(snapshot_dir, number)
        try:
            with open(snap, "x", encoding="utf-8") as fh:
                fh.write(body)
            break
        except FileExistsError:
            continue
    try:
        gh.graphql(_UPDATE, {"input": {"fieldId": field["id"], "singleSelectOptions": options}})
        fresh = _status_field(owner, number)
        restored = _restore_items(project_id, fresh, before, board.items(owner, number))
        names = {o["name"] for o in fresh["options"]}
        bad = [i["id"] for i in board.items(owner, number)
               if before.get(i["id"]) is not None and i["status"] != _resolve(before[i["id"]], names)]
    except Exception as e:  # any failure after the update must still point at the snapshot
        raise StatusError(f"status update failed ({e!r}). Restore with: {_hint(snap)}") from e
    if bad:
        raise StatusError(f"{len(bad)} item(s) did not get their status back. Restore with: {_hint(snap)}")
    return {**report, "restored": restored, "snapshot": str(snap)}


def restore(snapshot):
    data = json.loads(Path(snapshot).read_text(encoding="utf-8"))
    owner, number = data["owner"], data["number"]
    field = _status_field(owner, number)
    return _restore_items(data["project_id"], field, data["items"], board.items(owner, number))
