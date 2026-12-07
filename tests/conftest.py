import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugin" / "scripts"))

from pmlib import gh  # noqa: E402


class FakeGh:
    def __init__(self):
        self.calls = []
        self._routes = []

    def on(self, *prefix, out):
        self._routes.append((list(prefix), out))

    def __call__(self, args, input=None):
        self.calls.append((list(args), input))
        best = None
        for prefix, out in self._routes:
            if args[: len(prefix)] == prefix and (best is None or len(prefix) >= len(best[0])):
                best = (prefix, out)
        if best is None:
            raise AssertionError(f"unexpected gh call: {args}")
        out = best[1]
        if isinstance(out, Exception):
            raise out
        return out(args, input) if callable(out) else out


@pytest.fixture
def fake_gh(monkeypatch):
    fake = FakeGh()
    monkeypatch.setattr(gh, "run", fake)
    return fake
