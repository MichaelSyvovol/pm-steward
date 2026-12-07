import json

import pytest

from pmlib import config, filing, gh

OWNER, REPO = "octo-owner", "octo-owner/demo"
STATUS = {"id": "F_status", "name": "Status", "options": [
    {"id": "s1", "name": "Todo"}, {"id": "s2", "name": "In Progress"},
    {"id": "s3", "name": "In Review"}, {"id": "s4", "name": "Done"}]}
SIZE = {"id": "F_size", "name": "Size", "options": [
    {"id": "z1", "name": "S"}, {"id": "z2", "name": "M"}, {"id": "z3", "name": "L"}]}


def item(title="Fix the parser", **kw):
    d = {"title": title, "type": "bug", "area": "cli", "priority": "P2",
         "priority_reason": "blocks filing", "size": "M", "milestone": "Features",
         "problem": "p", "proposal": "q", "done_when": "it parses", "non_goals": "none",
         "source": "review", "source_date": "2026-12-01"}
    d.update(kw)
    return d


@pytest.fixture
def root(tmp_path):
    cfg = config.defaults(REPO, OWNER, 7, ["cli", "docs"])
    config.save(tmp_path, cfg)
    return tmp_path


def board_routes(fake, issues=(), board_items=(), fields=(STATUS, SIZE)):
    fake.on("issue", "list", out=json.dumps(list(issues)))
    fake.on("project", "view", out=json.dumps({"id": "PVT_1", "url": "u"}))
    fake.on("project", "field-list", out=json.dumps({"fields": list(fields)}))
    fake.on("project", "item-list", out=json.dumps({"items": list(board_items)}))
    fake.on("project", "item-add", out=json.dumps({"id": "PVTI_new"}))
    fake.on("project", "item-edit", out="")


def card(id, number, title, status=None, size=None, repo=REPO):
    d = {"id": id, "title": title,
         "content": {"type": "Issue", "number": number, "repository": repo}}
    if status:
        d["status"] = status
    if size:
        d["size"] = size
    return d


def issue(number, title):
    return {"number": number, "title": title, "url": f"https://github.com/{REPO}/issues/{number}"}


def calls(fake, *prefix):
    return [(a, i) for a, i in fake.calls if a[: len(prefix)] == list(prefix)]


def test_file_validates_all_before_any_call(fake_gh, root):
    with pytest.raises(ValueError):
        filing.file_items(root, [item(), item("Bad", size="XL")], False)
    assert fake_gh.calls == []


def test_file_creates_with_stdin_body_labels_milestone_and_sets_todo_and_size(fake_gh, root):
    board_routes(fake_gh)
    fake_gh.on("issue", "create", out=f"https://github.com/{REPO}/issues/12\n")
    out = filing.file_items(root, [item()], False)
    args, body = calls(fake_gh, "issue", "create")[0]
    assert ["--body-file", "-"] == args[args.index("--body-file"):args.index("--body-file") + 2]
    assert "## Done when" in body and "—" in body
    assert args.count("--label") == 3
    assert args[args.index("--milestone") + 1] == "Features"
    edits = [a for a, _ in calls(fake_gh, "project", "item-edit")]
    assert {(a[a.index("--field-id") + 1], a[a.index("--single-select-option-id") + 1])
            for a in edits} == {("F_status", "s1"), ("F_size", "z2")}
    assert out == [f"#12 https://github.com/{REPO}/issues/12 Fix the parser"]


def test_file_skips_exact_duplicate_case_insensitive(fake_gh, root):
    board_routes(fake_gh, [issue(5, "fix  THE parser")], [card("PVTI_5", 5, "x", "Todo", "M")])
    out = filing.file_items(root, [item()], False)
    assert out == ["skip (exists): #5 fix  THE parser"]
    assert not calls(fake_gh, "issue", "create")
    assert not calls(fake_gh, "project", "item-edit")


def test_file_completes_existing_issue_missing_from_board(fake_gh, root):
    board_routes(fake_gh, [issue(5, "Fix the parser")])
    out = filing.file_items(root, [item()], False)
    assert out == ["skip (exists): #5 Fix the parser", "complete #5"]
    assert calls(fake_gh, "project", "item-add")[0][0][-3] == f"https://github.com/{REPO}/issues/5"
    assert len(calls(fake_gh, "project", "item-edit")) == 2


def test_file_recovers_when_create_errors_but_issue_exists(fake_gh, root):
    listed = []

    def lister(args, input):
        return json.dumps(listed)

    board_routes(fake_gh)
    fake_gh.on("issue", "list", out=lister)

    def create(args, input):
        listed.append(issue(9, "Fix the parser"))
        raise gh.GhError("network dropped")

    fake_gh.on("issue", "create", out=create)
    out = filing.file_items(root, [item()], False)
    assert len(calls(fake_gh, "issue", "create")) == 1
    assert len(calls(fake_gh, "project", "item-add")) == 1
    assert out[0].startswith("#9 ")


def test_file_reraises_when_create_errors_and_issue_missing(fake_gh, root):
    board_routes(fake_gh)
    fake_gh.on("issue", "create", out=gh.GhError("boom"))
    with pytest.raises(gh.GhError):
        filing.file_items(root, [item()], False)


def test_file_prints_similar_warnings_and_dry_run_makes_no_mutations(fake_gh, root):
    board_routes(fake_gh, [issue(3, "Fix parser crash on empty input")])
    out = filing.file_items(root, [item("Fix the parser crash")], True)
    assert out[0] == "similar: #3 Fix parser crash on empty input"
    assert out[1].startswith("would file: Fix the parser crash [bug, area:cli, P2] Features M")
    assert not [a for a, _ in fake_gh.calls if a[0] == "issue" and a[1] != "list"]
    assert not calls(fake_gh, "project", "item-add") and not calls(fake_gh, "project", "item-edit")


def test_missing_board_field_stops_before_any_mutation(fake_gh, root):
    board_routes(fake_gh, fields=(STATUS,))
    with pytest.raises(ValueError, match="no Size field"):
        filing.file_items(root, [item()], False)
    assert not calls(fake_gh, "issue", "create")


def test_issue_list_uses_limit_1000(fake_gh, root):
    board_routes(fake_gh)
    filing.file_items(root, [item()], True)
    args = calls(fake_gh, "issue", "list")[0][0]
    assert ["--limit", "1000"] == args[args.index("--limit"):args.index("--limit") + 2]
    assert "all" == args[args.index("--state") + 1]


def test_move_refuses_done_and_todo(fake_gh, root):
    for s in ("Done", "Todo"):
        with pytest.raises(ValueError, match="only In Progress or In Review"):
            filing.move(root, 5, s)
    assert fake_gh.calls == []


def test_move_sets_in_review(fake_gh, root):
    board_routes(fake_gh, board_items=[card("PVTI_5", 5, "x", "Todo")])
    assert filing.move(root, 5, "In Review") == "moved #5 to In Review"
    a = calls(fake_gh, "project", "item-edit")[0][0]
    assert a[a.index("--single-select-option-id") + 1] == "s3"


def test_move_unknown_issue_raises(fake_gh, root):
    board_routes(fake_gh)
    with pytest.raises(ValueError):
        filing.move(root, 5, "In Review")


def test_add_source_appends_once(fake_gh, root):
    fake_gh.on("issue", "view", out=json.dumps({"body": "## Problem\nx"}))
    fake_gh.on("issue", "edit", out="")
    assert filing.add_source(root, 5, "review", "2026-12-01") == "added #5"
    args, body = calls(fake_gh, "issue", "edit")[0]
    assert "--body-file" in args and body == "## Problem\nx\n\nSource: review (2026-12-01)"


def test_add_source_unchanged_and_validates(fake_gh, root):
    fake_gh.on("issue", "view", out=json.dumps({"body": "x\n\nSource: review (2026-12-01)"}))
    assert filing.add_source(root, 5, "review", "2026-12-02") == "unchanged #5"
    assert not calls(fake_gh, "issue", "edit")
    for src, d in (("nope", "2026-12-01"), ("review", "2026-13-01")):
        with pytest.raises(ValueError):
            filing.add_source(root, 5, src, d)


def test_file_closed_exact_match_is_only_skipped(fake_gh, root):
    board_routes(fake_gh, [dict(issue(5, "Fix the parser"), state="CLOSED")])
    out = filing.file_items(root, [item()], False)
    assert out == ["skip (exists): #5 Fix the parser"]
    assert not calls(fake_gh, "project", "item-add") and not calls(fake_gh, "project", "item-edit")
    assert "state" in calls(fake_gh, "issue", "list")[0][0][-1]


def test_file_partial_lines_survive_a_failure(fake_gh, root):
    board_routes(fake_gh)
    made = []

    def create(args, input):
        if made:
            raise gh.GhError("boom")
        made.append(1)
        return f"https://github.com/{REPO}/issues/12"

    fake_gh.on("issue", "create", out=create)
    lines = []
    with pytest.raises(gh.GhError):
        filing.file_items(root, [item(), item("Other thing entirely")], False, out=lines)
    assert lines == [f"#12 https://github.com/{REPO}/issues/12 Fix the parser"]


def test_file_ignores_cards_of_other_repositories(fake_gh, root):
    board_routes(fake_gh, [issue(5, "Fix the parser")],
                 [card("PVTI_x", 5, "x", "Todo", "M", repo="octo-owner/other")])
    out = filing.file_items(root, [item()], False)
    assert out[-1] == "complete #5"
    assert len(calls(fake_gh, "project", "item-add")) == 1


def test_move_ignores_cards_of_other_repositories(fake_gh, root):
    board_routes(fake_gh, board_items=[card("PVTI_x", 5, "x", "Todo", repo="octo-owner/other")])
    with pytest.raises(ValueError):
        filing.move(root, 5, "In Review")
    assert not calls(fake_gh, "project", "item-edit")


def test_file_matches_card_repo_case_insensitively(fake_gh, root):
    board_routes(fake_gh, [issue(5, "Fix the parser")],
                 [card("PVTI_5", 5, "x", "In Progress", "M", repo="Octo-Owner/Demo")])
    out = filing.file_items(root, [item()], False)
    assert out == ["skip (exists): #5 Fix the parser"]
    assert not calls(fake_gh, "project", "item-add") and not calls(fake_gh, "project", "item-edit")


def test_move_matches_card_repo_case_insensitively(fake_gh, root):
    board_routes(fake_gh, board_items=[card("PVTI_5", 5, "x", "Todo", repo="Octo-Owner/Demo")])
    assert filing.move(root, 5, "In Review") == "moved #5 to In Review"


def test_file_empty_create_output_is_a_gh_error_not_index_error(fake_gh, root):
    board_routes(fake_gh)
    fake_gh.on("issue", "create", out="")
    with pytest.raises(gh.GhError):
        filing.file_items(root, [item()], False)
