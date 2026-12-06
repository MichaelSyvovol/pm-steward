import datetime
import re

TYPES = ("bug", "enhancement", "documentation")
PRIORITIES = ("P1", "P2", "P3")
SIZES = ("S", "M", "L")
SOURCES = ("review", "brainstorm", "backlog", "owner request")
TEXT_FIELDS = ("title", "priority_reason", "problem", "proposal", "done_when", "non_goals")
REQUIRED = (
    "title", "type", "area", "priority", "priority_reason", "size", "milestone",
    "problem", "proposal", "done_when", "non_goals", "source", "source_date",
)
SIMILAR = 0.6
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SOURCE_RE = re.compile(r"^Source: .+ \(\d{4}-\d{2}-\d{2}\)$")


def validate_item(item, cfg, index=None):
    title = item.get("title")
    prefix = (title if isinstance(title, str) and title.strip() else f"#{index}") + ": "
    errs = []
    for key in item:
        if key not in REQUIRED:
            errs.append(f"{prefix}unknown key '{key}'")
    for key in REQUIRED:
        v = item.get(key)
        if not isinstance(v, str) or not v.strip():
            errs.append(f"{prefix}{key} is missing or empty")
    enums = {
        "type": TYPES,
        "priority": PRIORITIES,
        "size": SIZES,
        "source": SOURCES,
        "area": cfg["areas"],
        "milestone": cfg["milestones"],
    }
    for key, allowed in enums.items():
        v = item.get(key)
        if isinstance(v, str) and v.strip() and v not in allowed:
            errs.append(f"{prefix}{key} '{v}' must be one of: {', '.join(allowed)}")
    d = item.get("source_date")
    if isinstance(d, str) and d.strip():
        try:
            if not _DATE_RE.match(d):
                raise ValueError
            datetime.date.fromisoformat(d)
        except ValueError:
            errs.append(f"{prefix}source_date '{d}' must be a real date YYYY-MM-DD")
    return errs


def source_line(source, date):
    return f"Source: {source} ({date})"


def render_body(item):
    return (
        f"## Problem\n{item['problem']}\n\n"
        f"## Proposal\n{item['proposal']}\n\n"
        f"## Done when\n{item['done_when']}\n\n"
        f"## Non-goals\n{item['non_goals']}\n\n"
        f"## Priority\n{item['priority']} — {item['priority_reason']}\n\n"
        f"## Size\n{item['size']}\n\n"
        + source_line(item["source"], item["source_date"])
    )


def labels_for(item):
    return [item["type"], "area:" + item["area"], item["priority"]]


def norm_title(title):
    return " ".join(title.casefold().split())


def _tokens(s):
    return {t for t in re.findall(r"[a-z0-9]+", s.casefold()) if len(t) >= 3}


def similarity(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def size_from_body(body):
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == "## Size":
            for nxt in lines[i + 1:]:
                if nxt.strip():
                    return nxt.strip() if nxt.strip() in SIZES else None
            return None
    return None


def has_source(body):
    return any(_SOURCE_RE.match(line) for line in body.splitlines())
