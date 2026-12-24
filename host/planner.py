"""Settings of the models: config.toml ([engine], [decision], [speech]) and the checks on what a model answers.

~/.config/voice-browser/config.toml, or config.toml in VOICE_BROWSER_HOME, or the file VOICE_BROWSER_CONFIG. There is
no default engine. Keys stay in the `env` file (and `secrets.env`) beside it.
"""

import json
import os
import re
import shutil
import tomllib
from pathlib import Path

from adapters import claude

SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|ACCOUNT_ID)$")


def home():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(os.path.expanduser(os.environ.get("VOICE_BROWSER_HOME") or str(Path(base) / "voice-browser")))


def config_path():
    return Path(os.environ.get("VOICE_BROWSER_CONFIG") or home() / "config.toml")


def load():
    path = config_path()
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise RuntimeError(f"cannot read {path}: {error}") from error


def engine():
    """The configured engine as {"type": "claude"|"command"|"openai", ...}, or {} without one."""
    table = dict(load().get("engine") or {})
    command = table.get("command") or []
    if table.get("type") == "command" and command and Path(command[0]).name == "claude":
        # a bare `claude -p` would read untrusted page text with its tools on: use the adapter's flags
        return {**table, "type": "claude", "path": command[0]}
    if not table and os.environ.get("VOICE_BROWSER_CLAUDE"):
        return {"type": "claude"}
    return table


NO_ENGINE = ('no engine configured: add [engine] with type = "claude", "command" or "openai" to {path} '
             "(an install from before this setting: run bin/install again)")


def models(current=None):
    """What the panel offers."""
    current = engine() if current is None else current
    listed = [str(m) for m in current.get("models") or []]
    if not listed and current.get("type") == "claude":
        return list(claude.MODELS)
    return listed or ([current["model"]] if current.get("model") else [])


def child_environment(current):
    """A command line agent gets your environment without keys; name the ones it needs in [engine] pass_env."""
    keep = set(current.get("pass_env") or [])
    return {k: v for k, v in os.environ.items() if k in keep or not SECRET_NAME.search(k)}


def with_schema(prompt, schema):
    return (f"{prompt}\n\nAnswer with one JSON object and nothing else, valid against this JSON schema:\n"
            f"{json.dumps(schema)}")


def validate(value, schema, where="answer"):
    """The subset of JSON Schema the host uses: type (or a list of types), properties, required, items."""
    types = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
    wanted = schema.get("type")
    if wanted:
        names = wanted if isinstance(wanted, list) else [wanted]
        if not any(isinstance(value, types[n]) for n in names):
            raise RuntimeError(f"the engine's {where} is not of type {' or '.join(names)}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                raise RuntimeError(f"the engine's {where} lacks {key!r}")
        for key, child in schema.get("properties", {}).items():
            if key in value:
                validate(value[key], child, key)
    if isinstance(value, list) and "items" in schema:
        for item in value:
            validate(item, schema["items"], where)


def parse_answer(text, schema):
    found = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(found.group(0) if found else "")
    except ValueError:
        raise RuntimeError(f"the engine did not answer with JSON: {text[:200]}") from None
    validate(data, schema)
    return data


def speech():
    """The [speech] table: who turns dictation into text. No default."""
    return dict(load().get("speech") or {})


def speech_provider():
    """ "cloudflare", "openai", "command" or "off" (unset)."""
    return speech().get("provider") or "off"


def speech_needs():
    """What dictation needs, each with whether it is there."""
    table = speech()
    kind = table.get("provider") or "off"
    if kind == "cloudflare":
        needs = {n: bool(os.environ.get(n)) for n in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")}
        return {**needs, "[speech] model": bool(table.get("model"))}
    if kind == "openai":
        needs = {"[speech] base_url and model": bool(table.get("base_url") and table.get("model"))}
        if table.get("api_key_env"):
            needs[table["api_key_env"]] = bool(os.environ.get(table["api_key_env"]))
        return needs
    if kind == "command":
        command = table.get("command") or []
        return {"[speech] command": bool(command and shutil.which(command[0]))}
    return {"[speech] in config.toml": False}


def decision_type():
    """ "typesafe" (Jev, the default when its key is set) or "engine"."""
    chosen = (load().get("decision") or {}).get("type")
    if chosen:
        return chosen
    return "typesafe" if os.environ.get("TYPESAFE_API_KEY") or not engine() else "engine"
