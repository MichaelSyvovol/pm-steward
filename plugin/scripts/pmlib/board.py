from pmlib import gh

MARK_START = "<!-- pm-steward:start -->"
MARK_END = "<!-- pm-steward:end -->"

_EDIT = "mutation($input: UpdateProjectV2Input!){updateProjectV2(input:$input){projectV2{id}}}"
_WORKFLOWS = "query($id: ID!){node(id:$id){... on ProjectV2{workflows(first:50){nodes{name enabled}}}}}"


def view(owner, number):
    return gh.run_json(["project", "view", str(number), "--owner", owner, "--format", "json"])


def create(owner, title):
    return gh.run_json(["project", "create", "--owner", owner, "--title", title, "--format", "json"])


def link(owner, number, repo):
    gh.run(["project", "link", str(number), "--owner", owner, "--repo", repo])


def fields(owner, number):
    data = gh.run_json(["project", "field-list", str(number), "--owner", owner,
                        "--format", "json", "--limit", "100"])
    return [{**f, "options": f.get("options") or []} for f in data.get("fields", [])]


def field(owner, number, name):
    return next((f for f in fields(owner, number) if f["name"].lower() == name.lower()), None)


def ensure_size_field(owner, number):
    f = field(owner, number, "Size")
    if f is None:
        gh.run(["project", "field-create", str(number), "--owner", owner, "--name", "Size",
                "--data-type", "SINGLE_SELECT", "--single-select-options", "S,M,L"])
        return field(owner, number, "Size")
    if not {"S", "M", "L"} <= {o["name"].upper() for o in f["options"]}:
        raise ValueError("Size field exists but lacks the options S, M, L")
    return f


def items(owner, number):
    data = gh.run_json(["project", "item-list", str(number), "--owner", owner,
                        "--format", "json", "--limit", "1000"])
    return [{"id": i["id"], "number": (i.get("content") or {}).get("number"),
             "repo": (i.get("content") or {}).get("repository"),
             "title": i.get("title"), "status": i.get("status"), "size": i.get("size")}
            for i in data.get("items", [])]


def add_item(owner, number, url):
    return gh.run_json(["project", "item-add", str(number), "--owner", owner,
                        "--url", url, "--format", "json"])["id"]


def set_option(project_id, item_id, field, option_name):
    opt = next((o for o in field["options"] if o["name"].lower() == option_name.lower()), None)
    if opt is None:
        raise ValueError(f"No option {option_name!r} in field {field['name']!r}")
    gh.run(["project", "item-edit", "--id", item_id, "--project-id", project_id,
            "--field-id", field["id"], "--single-select-option-id", opt["id"]])


def workflows(project_id):
    data = gh.graphql(_WORKFLOWS, {"id": project_id})
    return {n["name"]: n["enabled"] for n in data["node"]["workflows"]["nodes"]}


def merge_readme(existing, section):
    text = existing or ""
    ns, ne = text.count(MARK_START), text.count(MARK_END)
    if ns == 0 and ne == 0:
        return f"{text}\n\n{MARK_START}\n{section}\n{MARK_END}"
    s = text.find(MARK_START)
    e = text.find(MARK_END, s + 1) if s != -1 else -1
    if ns != 1 or ne != 1 or e == -1:
        raise ValueError("the project README has an unmatched or repeated pm-steward marker; "
                         "fix it in the project settings")
    return f"{text[:s + len(MARK_START)]}\n{section}\n{text[e:]}"


def edit(project_id, readme=None, description=None):
    inp = {"projectId": project_id}
    if readme is not None:
        inp["readme"] = readme
    if description is not None:
        inp["shortDescription"] = description
    gh.graphql(_EDIT, {"input": inp})
