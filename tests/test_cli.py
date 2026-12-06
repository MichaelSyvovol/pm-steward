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


def test_unimplemented_returns_2(capsys):
    assert pm.main(["move", "3", "--status", "Todo"]) == 2
    assert "not implemented" in capsys.readouterr().err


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
