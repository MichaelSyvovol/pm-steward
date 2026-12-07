import json
import shutil
import subprocess

import pytest

import pm
from pmlib import config, gh


def test_cli_errors_are_one_line(monkeypatch, capsys):
    monkeypatch.setattr(pm, "_check_private", lambda a: (_ for _ in ()).throw(gh.GhError("x")))
    assert pm.main(["check-private", "docs/security"]) == 1
    cap = capsys.readouterr()
    assert cap.err == "error: x\n"


def test_parser_registers_all_subcommands():
    sub = [a for a in pm.build_parser()._actions if a.dest == "command"][0]
    assert set(sub.choices) == {
        "setup", "file", "move", "add-source", "restore-status", "check-private"}


def test_restore_status_prints_count(monkeypatch, capsys):
    monkeypatch.setattr(pm.status, "restore", lambda snap: 3)
    assert pm.main(["restore-status", "snap.json"]) == 0
    assert capsys.readouterr().out == "restored 3\n"


def test_setup_prints_done_lines_before_error(monkeypatch, capsys, tmp_path):
    def boom(**kw):
        kw["out"].append("created label x")
        raise gh.GhError("late")
    monkeypatch.setattr(pm, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(pm.setup, "run", boom)
    assert pm.main(["setup", "--repo", "octo-owner/demo", "--areas", "a"]) == 1
    cap = capsys.readouterr()
    assert cap.out == "created label x\n" and cap.err == "error: late\n"


def test_setup_maps_args_to_run(monkeypatch, capsys, tmp_path):
    got = {}
    monkeypatch.setattr(pm, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(pm.setup, "run", lambda **kw: got.update(kw) or kw["out"].append("done"))
    assert pm.main(["setup", "--repo", "octo-owner/demo", "--areas", "a, b,", "--dry-run"]) == 0
    assert got["areas"] == ["a", "b"] and got["dry_run"] is True and got["project"] is None
    assert got["security_dir"] == "docs/security" and got["backlog"] == "docs/backlog.md"
    assert got["partner"] == "codex" and got["root"] == tmp_path
    assert capsys.readouterr().out == "done\n"


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_cli_check_private_exit_codes(tmp_path, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("docs/security/\n", encoding="utf-8")
    assert pm.main(["check-private", str(tmp_path / "docs" / "security")]) == 0
    capsys.readouterr()
    assert pm.main(["check-private", str(tmp_path / "other")]) == 1
    assert "add this line to .gitignore: other/" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_repo_root(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.chdir(tmp_path)
    assert pm.repo_root().resolve() == tmp_path.resolve()


def test_repo_root_outside(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    with pytest.raises(ValueError, match="not inside a git repository"):
        pm.repo_root()


def test_config_trailing_newline_rejected():
    cfg = config.defaults("octo-owner/demo", "octo-owner", 7, ["core\n"])
    assert config.validate(cfg)
    cfg = config.defaults("octo-owner/demo\n", "octo-owner", 7, ["core"])
    assert config.validate(cfg)


def test_config_load_corrupt_and_non_object(tmp_path):
    p = tmp_path / config.PATH
    p.parent.mkdir(parents=True)
    p.write_text("{nope", encoding="utf-8")
    with pytest.raises(config.ConfigError):
        config.load(tmp_path)
    p.write_text(json.dumps([1]), encoding="utf-8")
    with pytest.raises(config.ConfigError):
        config.load(tmp_path)


def test_gh_missing_binary(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("gh")
    monkeypatch.setattr(gh.subprocess, "run", boom)
    with pytest.raises(gh.GhError, match="gh CLI not found"):
        gh.run(["api"])


def test_graphql_non_object(monkeypatch):
    monkeypatch.setattr(gh, "run_json", lambda *a, **k: [1])
    with pytest.raises(gh.GhError):
        gh.graphql("q")


def test_main_writes_utf8_even_on_a_cp1252_stdout(monkeypatch):
    import io
    import sys
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252", errors="strict"))
    monkeypatch.setattr(pm, "_check_private", lambda a: print("a \u2192 \u0431") or 0)
    assert pm.main(["check-private", "x"]) == 0
    sys.stdout.flush()
    assert raw.getvalue().decode("utf-8").strip() == "a \u2192 \u0431"


def test_file_prints_finished_lines_before_the_error(monkeypatch, tmp_path, capsys):
    f = tmp_path / "i.json"
    f.write_text("[]", encoding="utf-8")

    def boom(root, items, dry, out=None):
        out.append("#1 u t")
        raise gh.GhError("late")

    monkeypatch.setattr(pm.filing, "file_items", boom)
    monkeypatch.setattr(pm, "repo_root", lambda: tmp_path)
    assert pm.main(["file", str(f)]) == 1
    cap = capsys.readouterr()
    assert cap.out == "#1 u t\n" and cap.err == "error: late\n"


def test_file_rejects_non_object_items_in_one_line(monkeypatch, tmp_path, capsys):
    f = tmp_path / "i.json"
    f.write_text("[1]", encoding="utf-8")
    monkeypatch.setattr(pm, "repo_root", lambda: tmp_path)
    assert pm.main(["file", str(f)]) == 1
    assert capsys.readouterr().err == "error: the issues file must hold a JSON list of objects\n"


def test_main_catches_key_and_type_errors(monkeypatch, capsys):
    for exc in (KeyError("k"), TypeError("t")):
        monkeypatch.setattr(pm, "_check_private", lambda a, e=exc: (_ for _ in ()).throw(e))
        assert pm.main(["check-private", "x"]) == 1
        assert capsys.readouterr().err.startswith("error: ")
