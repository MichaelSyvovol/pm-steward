import json
import subprocess


class GhError(RuntimeError):
    pass


def run(args, input=None):
    try:
        p = subprocess.run(
            ["gh", *args],
            input=input,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except FileNotFoundError:
        raise GhError("gh CLI not found: install it from https://cli.github.com")
    if p.returncode != 0:
        raise GhError((p.stderr or p.stdout or "").strip())
    return (p.stdout or "").strip()


def run_json(args, input=None):
    return json.loads(run(args, input=input))


def graphql(query, variables=None):
    payload = json.dumps({"query": query, "variables": variables or {}})
    resp = run_json(["api", "graphql", "--input", "-"], input=payload)
    if not isinstance(resp, dict):
        raise GhError("unexpected GitHub response")
    if resp.get("errors"):
        raise GhError("; ".join(e.get("message", str(e)) for e in resp["errors"]))
    return resp["data"]
