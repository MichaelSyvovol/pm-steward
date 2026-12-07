import json

import pytest

from pmlib import board

SIZE = {"id": "PVTSSF_z", "name": "Size", "type": "ProjectV2SingleSelectField",
        "options": [{"id": "o1", "name": "S"}, {"id": "o2", "name": "M"}, {"id": "o3", "name": "L"}]}
TITLE = {"id": "PVTF_t", "name": "Title", "type": "ProjectV2Field"}


def fl(*fields):
    return json.dumps({"fields": list(fields), "totalCount": len(fields)})


def test_items_uses_limit_1000_and_maps_fields(fake_gh):
    data = {"items": [
        {"id": "PVTI_a", "title": "A", "status": "Todo", "size": "M",
         "content": {"type": "Issue", "number": 11, "title": "A", "repository": "octo-owner/demo"}},
        {"id": "PVTI_b", "title": "Draft", "content": {"type": "DraftIssue", "title": "Draft"}},
    ], "totalCount": 2}
    fake_gh.on("project", "item-list", out=json.dumps(data))
    got = board.items("octo-owner", 7)
    args, _ = fake_gh.calls[0]
    assert ["--limit", "1000"] == args[args.index("--limit"):args.index("--limit") + 2]
    assert got[0] == {"id": "PVTI_a", "number": 11, "repo": "octo-owner/demo", "title": "A", "status": "Todo", "size": "M"}
    assert got[1]["repo"] is None and got[1]["number"] is None and got[1]["status"] is None and got[1]["size"] is None


def test_ensure_size_field_creates_when_missing(fake_gh):
    state = {"created": False}

    def listing(args, input):
        return fl(TITLE, SIZE) if state["created"] else fl(TITLE)

    def create(args, input):
        state["created"] = True
        return "{}"

    fake_gh.on("project", "field-list", out=listing)
    fake_gh.on("project", "field-create", out=create)
    assert board.ensure_size_field("octo-owner", 7)["name"] == "Size"
    args = [c for c, _ in fake_gh.calls if c[1] == "field-create"][0]
    assert "SINGLE_SELECT" in args and "S,M,L" in args


def test_ensure_size_field_keeps_existing(fake_gh):
    fake_gh.on("project", "field-list", out=fl(TITLE, SIZE))
    assert board.ensure_size_field("octo-owner", 7)["id"] == "PVTSSF_z"
    assert not any(c[1] == "field-create" for c, _ in fake_gh.calls)


def test_ensure_size_field_rejects_bad_options(fake_gh):
    bad = dict(SIZE, options=[{"id": "o1", "name": "S"}, {"id": "o2", "name": "XL"}])
    fake_gh.on("project", "field-list", out=fl(bad))
    with pytest.raises(ValueError):
        board.ensure_size_field("octo-owner", 7)


def test_set_option_matches_case_insensitively_and_rejects_unknown(fake_gh):
    fake_gh.on("project", "item-edit", out="")
    board.set_option("PVT_x1", "PVTI_a", SIZE, "m")
    args, _ = fake_gh.calls[0]
    assert args[args.index("--single-select-option-id") + 1] == "o2"
    with pytest.raises(ValueError):
        board.set_option("PVT_x1", "PVTI_a", SIZE, "XXL")


def test_workflows_maps_names(fake_gh):
    resp = {"data": {"node": {"workflows": {"nodes": [
        {"name": "Item closed", "enabled": True}, {"name": "Auto-add", "enabled": False}]}}}}
    fake_gh.on("api", "graphql", out=json.dumps(resp))
    assert board.workflows("PVT_x1") == {"Item closed": True, "Auto-add": False}


def test_merge_readme_appends_keeps_hero_and_is_idempotent():
    once = board.merge_readme("![hero](x.jpg)", "body")
    assert once == f"![hero](x.jpg)\n\n{board.MARK_START}\nbody\n{board.MARK_END}"
    assert board.merge_readme(once, "body") == once
    assert board.merge_readme(None, "b").startswith("\n\n" + board.MARK_START)


def test_merge_readme_replaces_between_markers_only():
    old = f"top\n{board.MARK_START}\nold\n{board.MARK_END}\nbottom"
    assert board.merge_readme(old, "new") == f"top\n{board.MARK_START}\nnew\n{board.MARK_END}\nbottom"


def test_edit_sends_only_given_keys_on_stdin(fake_gh):
    fake_gh.on("api", "graphql", out=json.dumps({"data": {"updateProjectV2": {"projectV2": {"id": "P"}}}}))
    board.edit("PVT_x1", readme="# secret body")
    args, stdin = fake_gh.calls[0]
    assert "secret body" not in " ".join(args)
    assert json.loads(stdin)["variables"] == {"input": {"projectId": "PVT_x1", "readme": "# secret body"}}
    board.edit("PVT_x1", description="d")
    assert json.loads(fake_gh.calls[1][1])["variables"]["input"] == {"projectId": "PVT_x1", "shortDescription": "d"}


@pytest.mark.parametrize("text", [
    f"a {board.MARK_START} b",
    f"a {board.MARK_END} b",
    f"{board.MARK_END}\nx\n{board.MARK_START}",
    f"{board.MARK_START}\n1\n{board.MARK_END}\n{board.MARK_START}\n2\n{board.MARK_END}",
])
def test_merge_readme_refuses_broken_markers(text):
    with pytest.raises(ValueError, match="unmatched or repeated"):
        board.merge_readme(text, "new")
