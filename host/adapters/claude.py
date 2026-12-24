"""The Claude Code adapter: `claude -p` with every tool, setting and server off, its own login, never an API key."""

import json
import os
import shutil
from pathlib import Path

MODELS = ("sonnet", "haiku")  # aliases the panel offers when [engine] lists none

# Only what claude needs to run and find its own login: never ANTHROPIC_API_KEY, so a key exported for another tool
# does not silently switch the planner to pay-per-token API billing.
ENV = ("HOME", "PATH", "USER", "LANG", "LC_ALL", "TMPDIR", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME",
       "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")


def find(path=None):
    return (os.environ.get("VOICE_BROWSER_CLAUDE") or path or shutil.which("claude")
            or str(Path.home() / ".local/bin/claude"))


def command(schema, model, path=None):
    # The prompt goes through stdin: an argument would show your command and page text to every local user (ps).
    return [find(path), "-p", "--model", model, "--effort", "low", "--output-format", "json",
            "--json-schema", json.dumps(schema), "--tools", "", "--no-session-persistence",
            "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands"]


def environment():
    return {k: os.environ[k] for k in ENV if k in os.environ}


def parse(out, err):
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude -p failed: {(err or out)[:300]}") from None
    if data.get("is_error") or not data.get("structured_output"):
        raise RuntimeError(f"claude -p: {str(data.get('result') or data)[:300]}")
    return data["structured_output"], data.get("duration_ms")
