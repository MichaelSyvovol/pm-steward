import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
RUNTIME = {".claude-plugin", "scripts", "skills", "agents", "hooks", "commands"}


def test_marketplace_points_at_plugin_dir():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert [(p["name"], p["source"]) for p in market["plugins"]] == [("pm-steward", "./plugin")]
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "pm-steward"


def test_plugin_dir_holds_runtime_only():
    entries = {p.name for p in PLUGIN.iterdir() if p.name != "__pycache__"}
    assert entries <= RUNTIME


def test_no_runtime_left_at_root():
    for name in ("scripts", "skills", "agents", "hooks"):
        assert not (ROOT / name).exists(), name
    assert [p.name for p in (ROOT / ".claude-plugin").iterdir()] == ["marketplace.json"]
