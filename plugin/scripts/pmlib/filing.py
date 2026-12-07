import datetime
import re

from pmlib import board, config, gh, standard

MOVABLE = ("In Progress", "In Review")


def _list_issues(repo):
    return gh.run_json(["issue", "list", "-R", repo, "--state", "all", "--limit", "1000",
                        "--json", "number,title,url,state"])


def _find(issues, title):
    key = standard.norm_title(title)
    return next((i for i in issues if standard.norm_title(i["title"]) == key), None)


def _board_fields(owner, number):
    project = board.view(owner, number)
    fields = {}
    for name in ("Status", "Size"):
        fields[name] = board.field(owner, number, name)
        if fields[name] is None:
            raise ValueError(f"the board has no {name} field: run setup first")
    return project, fields["Status"], fields["Size"]


def file_items(root, items, dry_run, out=None):
    # `out` lets the caller keep the lines finished so far if a later item raises.
    out = [] if out is None else out
    cfg = config.load(root)
    errs = []
    for n, it in enumerate(items, 1):
        errs += standard.validate_item(it, cfg, n)
    if errs:
        raise ValueError("; ".join(errs))
    repo, owner, number = cfg["repo"], cfg["project"]["owner"], cfg["project"]["number"]
    project, f_status, f_size = _board_fields(owner, number)
    issues = _list_issues(repo)
    cards = {c["number"]: c for c in board.items(owner, number) if (c["repo"] or "").casefold() == repo.casefold()}
    for it in items:
        title = it["title"]
        exact = _find(issues, title)
        similar = [f"similar: #{i['number']} {i['title']}" for i in issues
                   if i is not exact and standard.similarity(title, i["title"]) >= standard.SIMILAR]
        if exact:
            out.append(f"skip (exists): #{exact['number']} {exact['title']}")
            out += similar
            if exact.get("state") == "CLOSED":
                continue
            c = cards.get(exact["number"])
            need = c is None or c["status"] is None or c["size"] is None
            if need and dry_run:
                out.append(f"would complete #{exact['number']}")
            elif need:
                item_id = c["id"] if c else board.add_item(owner, number, exact["url"])
                if c is None or c["status"] is None:
                    board.set_option(project["id"], item_id, f_status, "Todo")
                if c is None or c["size"] is None:
                    board.set_option(project["id"], item_id, f_size, it["size"])
                out.append(f"complete #{exact['number']}")
            continue
        out += similar
        labels = standard.labels_for(it)
        if dry_run:
            out.append(f"would file: {title} [{', '.join(labels)}] {it['milestone']} {it['size']}")
            continue
        args = ["issue", "create", "-R", repo, "--title", title, "--body-file", "-",
                "--milestone", it["milestone"]]
        for label in labels:
            args += ["--label", label]
        try:
            url = (gh.run(args, input=standard.render_body(it)).splitlines() or [""])[-1].strip()
            m = re.search(r"/issues/(\d+)$", url)
            if not m:
                raise gh.GhError("could not read the new issue number from gh output")
            created = {"number": int(m.group(1)), "title": title, "url": url}
        except gh.GhError:
            created = _find(_list_issues(repo), title)
            if created is None:
                raise
        issues.append(created)
        item_id = board.add_item(owner, number, created["url"])
        board.set_option(project["id"], item_id, f_status, "Todo")
        board.set_option(project["id"], item_id, f_size, it["size"])
        out.append(f"#{created['number']} {created['url']} {title}")
    return out


def move(root, number, status):
    if status not in MOVABLE:
        raise ValueError("only In Progress or In Review; Done is set by GitHub")
    cfg = config.load(root)
    owner, num = cfg["project"]["owner"], cfg["project"]["number"]
    project, f_status, _ = _board_fields(owner, num)
    card = next((c for c in board.items(owner, num) if c["number"] == number and (c["repo"] or "").casefold() == cfg["repo"].casefold()), None)
    if card is None:
        raise ValueError(f"issue #{number} is not on the board")
    board.set_option(project["id"], card["id"], f_status, status)
    return f"moved #{number} to {status}"


def add_source(root, number, source, date):
    if source not in standard.SOURCES:
        raise ValueError(f"source '{source}' must be one of: {', '.join(standard.SOURCES)}")
    try:
        if not standard._DATE_RE.match(date):
            raise ValueError
        datetime.date.fromisoformat(date)
    except ValueError:
        raise ValueError(f"date '{date}' must be a real date YYYY-MM-DD")
    repo = config.load(root)["repo"]
    body = gh.run_json(["issue", "view", str(number), "-R", repo, "--json", "body"])["body"] or ""
    if standard.has_source(body):
        return f"unchanged #{number}"
    gh.run(["issue", "edit", str(number), "-R", repo, "--body-file", "-"],
           input=body + "\n\n" + standard.source_line(source, date))
    return f"added #{number}"
