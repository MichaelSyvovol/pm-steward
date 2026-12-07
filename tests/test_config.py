import pytest

from pmlib import config
from pmlib.config import ConfigError


def base():
    return config.defaults("octo-owner/demo", "octo-owner", 7, ["core", "docs"])


def test_defaults_validate_clean():
    cfg = base()
    assert config.validate(cfg) == []
    assert cfg["milestones"] == ["Release polish", "Features", "Later"]
    assert cfg["brainstorm_partner"] == "codex"


def _mut(**kw):
    def f(cfg):
        cfg.update(kw)
    return f


def _number0(cfg):
    cfg["project"]["number"] = 0


@pytest.mark.parametrize(
    "mutate",
    [
        _mut(areas=[f"a{i}" for i in range(7)]),
        _mut(areas=["Bad Area"]),
        _mut(milestones=[]),
        _mut(security_dir="/abs"),
        _mut(security_dir="..\\x"),
        _mut(brainstorm_partner="gpt"),
        _number0,
    ],
)
def test_validate_rejects(mutate):
    cfg = base()
    mutate(cfg)
    assert len(config.validate(cfg)) == 1


def test_load_missing_says_run_setup(tmp_path):
    with pytest.raises(ConfigError, match="run setup first"):
        config.load(tmp_path)


def test_load_invalid_raises(tmp_path):
    cfg = base()
    cfg["areas"] = []
    config.save(tmp_path, cfg)
    with pytest.raises(ConfigError):
        config.load(tmp_path)


def test_save_then_load_roundtrip(tmp_path):
    cfg = base()
    path = config.save(tmp_path, cfg)
    assert path == tmp_path / config.PATH
    assert path.read_text(encoding="utf-8").endswith("}\n")
    assert config.load(tmp_path) == cfg
