import pytest

from pmlib import config, standard

CFG = config.defaults("octo-owner/demo", "octo-owner", 7, ["render", "ci"])


def item(**kw):
    base = {
        "title": "Remove stale cv.pdf on render",
        "type": "bug",
        "area": "render",
        "priority": "P2",
        "priority_reason": "wrong file shipped",
        "size": "S",
        "milestone": "Features",
        "problem": "Старий cv.pdf лишається — stale output",
        "proposal": "Delete it first",
        "done_when": "No stale file after render",
        "non_goals": "Caching",
        "source": "review",
        "source_date": "2026-12-06",
    }
    base.update(kw)
    return base


def test_render_body_exact():
    expected = (
        "## Problem\nСтарий cv.pdf лишається — stale output\n\n"
        "## Proposal\nDelete it first\n\n"
        "## Done when\nNo stale file after render\n\n"
        "## Non-goals\nCaching\n\n"
        "## Priority\nP2 — wrong file shipped\n\n"
        "## Size\nS\n\n"
        "Source: review (2026-12-06)"
    )
    assert standard.render_body(item()) == expected


def test_valid_item_has_no_errors():
    assert standard.validate_item(item(), CFG) == []


@pytest.mark.parametrize(
    "kw,field",
    [
        ({"type": "feature"}, "type"),
        ({"area": "nope"}, "area"),
        ({"priority": "P0"}, "priority"),
        ({"size": "XL"}, "size"),
        ({"milestone": "Someday"}, "milestone"),
        ({"source": "chat"}, "source"),
        ({"source_date": "6.12.2026"}, "source_date"),
        ({"done_when": "  "}, "done_when"),
        ({"assignee": "x"}, "assignee"),
    ],
)
def test_validate_item_errors(kw, field):
    errs = standard.validate_item(item(**kw), CFG)
    assert len(errs) == 1 and field in errs[0]
    assert errs[0].startswith("Remove stale cv.pdf on render: ")


def test_missing_field_and_index_prefix():
    it = item()
    del it["problem"]
    del it["title"]
    errs = standard.validate_item(it, CFG, index=3)
    assert len(errs) == 2 and all(e.startswith("#3: ") for e in errs)


def test_labels_for():
    assert standard.labels_for(item()) == ["bug", "area:render", "P2"]


def test_similarity():
    assert standard.similarity("Render: remove a stale cv.pdf", "Remove stale cv.pdf on render") >= standard.SIMILAR
    assert standard.similarity("Dedupe locations", "Telegram summary") == 0.0
    assert standard.similarity("", "abc") == 0.0


def test_norm_title():
    assert standard.norm_title(" Fix  CI\n") == "fix ci"


def test_size_from_body():
    assert standard.size_from_body(standard.render_body(item(size="L"))) == "L"
    assert standard.size_from_body("## Problem\nx") is None
    assert standard.size_from_body("## Size\n\nXL\n") is None


def test_has_source():
    assert standard.has_source("a\nSource: owner request (2026-12-06)")
    assert not standard.has_source("Source: x")
    assert standard.source_line("review", "2026-12-06") == "Source: review (2026-12-06)"
