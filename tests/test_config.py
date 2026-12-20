from tools_work.config import Settings


def test_api_key_from_env_is_stripped(monkeypatch):
    monkeypatch.setenv("TOOLS_WORK_API_KEY", "  abc  ")
    assert Settings.from_env().api_key == "abc"


def test_api_key_defaults_to_empty(monkeypatch):
    monkeypatch.delenv("TOOLS_WORK_API_KEY", raising=False)
    assert Settings.from_env().api_key == ""
