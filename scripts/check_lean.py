#!/usr/bin/env python3
"""Check an installed settings.json: lean tools on, and nothing a team needs turned off. Usage: check_lean.py FILE"""
import json
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    deny = set(json.load(f)["permissions"]["deny"])
lost = deny & {"Bash", "ToolSearch", "Task", "Agent", "SendMessage", "TaskStop", "Read", "Monitor", "WebSearch"}
if lost or "Edit" not in deny:
    sys.exit("lean settings wrong: " + (", ".join(sorted(lost)) or "Edit is not off"))
print("lean settings ok")
