import re
from pathlib import Path

import pm

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ["setup", "file-issues", "review-intake", "idea-rounds", "work-issue"]
DOCS = [ROOT / "plugin" / "skills" / s / "SKILL.md" for s in SKILLS] + [ROOT / "README.md"]


def _subcommands():
    sub = next(a for a in pm.build_parser()._actions if a.choices)
    return set(sub.choices)


def test_skills_have_frontmatter():
    for s in SKILLS:
        text = (ROOT / "plugin" / "skills" / s / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        assert m, s
        assert re.search(rf"^name: {re.escape(s)}$", m.group(1), re.M), s
        assert re.search(r"^description: \S", m.group(1), re.M), s


def test_mentioned_subcommands_exist():
    known = _subcommands()
    seen = 0
    for doc in DOCS:
        for word in re.findall(r'pm\.py"?\s+([a-z][\w-]*)', doc.read_text(encoding="utf-8")):
            seen += 1
            assert word in known, f"{doc.name}: unknown subcommand {word}"
    assert seen > 0


def test_readme_links_settings_and_workflows():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "/settings" in text and "/workflows" in text
