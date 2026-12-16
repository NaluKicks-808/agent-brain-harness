#!/usr/bin/env python3
"""Block Codex launches on an older model than GPT-6 (owner's decision, 2026-09-30).

owner: "There is already GPT6 Sol and GPT6 Astra; those should be our defaults."
A Bash call that runs codex-companion or `codex exec` must name a GPT-6 or newer model,
or name none while ~/.codex/config.toml defaults to one. Anything older is refused
with the fix in the message.
"""
import json, os, re, sys

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
if data.get("tool_name") != "Bash":
    sys.exit(0)
cmd = (data.get("tool_input") or {}).get("command", "")
launch = re.search(r"codex-companion\.mjs\s+task\b|\bcodex\s+exec\b", cmd)
if not launch:
    sys.exit(0)
# Resuming a thread keeps the model it started on; only fresh launches are checked.
if re.search(r"--resume(-last)?\b|\bexec\s+(resume|fork)\b", cmd) and "--model" not in cmd:
    sys.exit(0)
m = re.search(r"--model[ =]\s*['\"]?([\w.\-]+)", cmd)
# GPT-6 or newer, point releases included ("gpt-6-sol", "gpt-6.1-sol", "gpt-7-...").
OK = re.compile(r"^gpt-([6-9]|\d{2,})([.-]|$)")
if m and OK.match(m.group(1)):
    sys.exit(0)
if not m:
    # No --model: the launch uses the default in config.toml, which is fine if that is GPT-6+.
    try:
        with open(os.path.expanduser("~/.codex/config.toml"), encoding="utf-8") as f:
            # Only the part before the first [table]: a model inside a profile is not the default.
            # (tomllib needs Python 3.11; this hook runs on 3.9.)
            top = re.split(r"(?m)^\s*\[", f.read(), maxsplit=1)[0]
        d = re.search(r"""(?m)^\s*model\s*=\s*["']([^"']+)["']""", top)
        if d and OK.match(d.group(1)):
            sys.exit(0)
    except OSError:
        pass
named = m.group(1) if m else "no --model"
print(
    f"Codex launch refused: {named}. owner's default since 2026-09-30 is GPT-6: "
    "--model gpt-6-sol for bounded work, --model gpt-6-astra for demanding builds "
    "(adversarial reviews go to Astra). Relaunch with one of those.",
    file=sys.stderr,
)
sys.exit(2)
