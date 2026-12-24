"""The planner behind the engine setting: no default, strict answers, the upgrade of an older install."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import planner  # noqa: E402
import voice_browser_host as host  # noqa: E402


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_BROWSER_HOME", str(tmp_path))
    monkeypatch.setattr(host, "STATE", tmp_path / "state")
    for name in ("VOICE_BROWSER_CLAUDE", "VOICE_BROWSER_CONFIG", "CLOUDFLARE_API_TOKEN", "TYPESAFE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    host.STOP.clear()
    return tmp_path


def command_engine(home, answer, extra=""):
    script = home / "agent.py"
    script.write_text(f"import sys\nsys.stdin.read()\nprint({answer!r})\n")
    (home / "config.toml").write_text(f"[engine]\ntype = \"command\"\ncommand = "
                                      f"{json.dumps([sys.executable, str(script)])}\n{extra}")


def test_without_an_engine_nothing_is_guessed():
    with pytest.raises(RuntimeError, match="no engine configured"):
        host.claude_json("hi", host.ANSWER_SCHEMA, "")


def test_any_agent_can_answer_and_its_answer_is_checked(home):
    command_engine(home, 'Sure. {"answer": "42"}')
    assert host.claude_json("hi", host.ANSWER_SCHEMA, "")[0] == {"answer": "42"}
    command_engine(home, '{"answer": 42}')
    with pytest.raises(RuntimeError, match="not of type string"):
        host.claude_json("hi", host.ANSWER_SCHEMA, "")


def test_a_bare_claude_command_gets_the_adapter_flags(home):
    (home / "config.toml").write_text('[engine]\ntype = "command"\ncommand = ["claude", "-p"]\n')
    current = planner.engine()
    assert current["type"] == "claude" and "--tools" in host.claude_command({}, "sonnet")


def test_keys_do_not_reach_another_agent(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    assert "SOME_API_KEY" not in planner.child_environment({})
    assert planner.child_environment({"pass_env": ["SOME_API_KEY"]})["SOME_API_KEY"] == "secret"


def test_speech_is_off_without_keys_or_setting(home):
    assert planner.speech_provider() == "off"


def migrate(folder):
    loader = importlib.machinery.SourceFileLoader("migrate_config", str(ROOT / "bin/migrate-config"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("migrate_config", loader))
    loader.exec_module(module)
    return module.migrate(folder)


def test_upgrading_an_older_install_keeps_claude_and_its_text_model(home):
    (home / "env").write_text("TYPESAFE_API_KEY=t\nOPENROUTER_API_KEY=or\n")
    migrate(home)
    assert planner.engine() == {"type": "claude"}
    keys = host.parse_env_file((home / "env").read_text())
    assert keys["TEXT_MODEL_API_KEY"] == "or" and keys["TEXT_MODEL"]
    before = (home / "env").read_text()
    migrate(home)
    assert (home / "env").read_text() == before


def test_a_new_install_gets_no_engine(home):
    migrate(home)
    assert planner.engine() == {}


def test_the_engine_can_decide_but_only_among_what_the_page_offers(home):
    host.load_jev()
    page = {"url": "http://x/", "title": "t", "text": "x",
            "actions": [{"id": "a1", "kind": "click", "node": 1, "label": "Search"}]}
    command_engine(home, '{"operation": "CLICK", "target": "1"}')
    assert host.engine_choose("")(page, "search", [])["choice"] == "a1"
    command_engine(home, '{"operation": "CLICK", "target": "7"}')
    with pytest.raises(ValueError, match="nothing done"):
        host.engine_choose("")(page, "search", [])


def test_upgrading_fills_each_missing_text_model_setting(home):
    (home / "env").write_text("OPENROUTER_API_KEY=or\nTEXT_MODEL=my/model\n")
    migrate(home)
    keys = host.parse_env_file((home / "env").read_text())
    assert keys["TEXT_MODEL"] == "my/model" and keys["TEXT_MODEL_API_KEY"] == "or"
    assert keys["TEXT_MODEL_BASE_URL"] == "https://openrouter.ai/api/v1"


def test_a_broken_config_is_reported_not_fatal(home):
    (home / "config.toml").write_text("[engine\n")
    pong = host.health()
    assert pong["claude"] is False and "config.toml" in pong["error"]


def test_purge_removes_the_keys_and_the_settings(tmp_path):
    folder = tmp_path / "conf"
    folder.mkdir()
    for name in ("env", "secrets.env", "config.toml"):
        (folder / name).write_text("x=1\n")
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "VOICE_BROWSER_HOME": str(folder)}
    subprocess.run([str(ROOT / "bin/install"), "--uninstall", "--purge"], env=env, check=True, capture_output=True)
    assert not folder.exists()
