import json
import subprocess

import pytest

from pmlib import gh


def test_run_returns_stdout_and_raises_on_error(monkeypatch):
    seen = {}
    results = [
        subprocess.CompletedProcess([], 0, stdout="  ok\n", stderr=""),
        subprocess.CompletedProcess([], 1, stdout="", stderr="boom"),
    ]

    def fake_run(args, **kwargs):
        seen["args"] = args
        seen["kwargs"] = kwargs
        return results.pop(0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert gh.run(["issue", "list"], input="in") == "ok"
    assert seen["args"] == ["gh", "issue", "list"]
    assert seen["kwargs"]["encoding"] == "utf-8"
    assert seen["kwargs"]["input"] == "in"
    with pytest.raises(gh.GhError, match="boom"):
        gh.run(["x"])


def test_run_json_parses(fake_gh):
    fake_gh.on("repo", "view", out='{"a": 1}')
    assert gh.run_json(["repo", "view"]) == {"a": 1}


def test_graphql_sends_json_on_stdin_and_raises_on_errors(fake_gh):
    fake_gh.on("api", "graphql", "--input", "-", out=json.dumps({"data": {"x": 1}}))
    assert gh.graphql("query { x }", {"v": 2}) == {"x": 1}
    args, stdin = fake_gh.calls[0]
    assert args == ["api", "graphql", "--input", "-"]
    assert json.loads(stdin) == {"query": "query { x }", "variables": {"v": 2}}

    fake_gh.on("api", "graphql", "--input", "-", out=json.dumps({"errors": [{"message": "bad"}]}))
    with pytest.raises(gh.GhError, match="bad"):
        gh.graphql("query { x }")


def test_fake_gh_unmatched_and_exception(fake_gh):
    fake_gh.on("a", out=RuntimeError("nope"))
    with pytest.raises(RuntimeError):
        gh.run(["a", "b"])
    with pytest.raises(AssertionError, match="unexpected gh call"):
        gh.run(["z"])
