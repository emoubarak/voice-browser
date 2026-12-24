---
name: voice-browser
description: Install, configure and diagnose Voice Browser, a browser side panel that carries out spoken or typed commands in the user's own signed-in Chromium browser. Use when asked to set it up, choose which model plans for it, or find why the panel says incomplete or does nothing.
---

# voice-browser

`voice-browser --help` is the reference. It is driven by a person in the side panel, not from the shell.

| Need | Command |
|---|---|
| Set up | `voice-browser install`, then load `extension/` in the browser (README, Install) |
| Why does it not work | `voice-browser doctor --json`, then `~/.local/state/voice-browser/host.log` |
| Settings | `voice-browser config` |
| Remove | `voice-browser uninstall` |

The model is `[engine]` in `config.toml`. A command line agent used there must have its tools off. Never turn off
"ask before irreversible clicks" for the user.
