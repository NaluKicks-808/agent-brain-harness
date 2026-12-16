#!/usr/bin/env python3
"""PreToolUse: refuse messages to paused leads. A message wakes the whole context.
Ids live in harness/paused_sessions.json under the selected Claude configuration.
A message that starts with [unpause] passes only when the owner's own newest prompt says
"unpause", or "wake" with the lead's name; the model's tag alone is not enough.
Any error allows the message."""
import json, os, re, sys


def last_owner_prompt(path):
    """Text of the newest user entry in the transcript that is not a tool result. '' if unreadable."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(max(0, os.path.getsize(path) - 600000))
            lines = fh.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return ''
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get('type') != 'user':
            continue
        c = (e.get('message') or {}).get('content')
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            texts = [b.get('text', '') for b in c if isinstance(b, dict) and b.get('type') == 'text']
            if texts:
                return '\n'.join(texts)
    return ''


def owner_allows(prompt, lead_name):
    t = prompt.lower().replace('\u2019', "'")
    # A negated instruction ("do not unpause") or a question about it ("how do I unpause") is not permission.
    if re.search(r"\b(not|never|no|don't|dont|won't|without|cannot|can't|how|why|what|when|should|if)\b[^.!?\n]*\b(unpause|wake)", t):
        return False
    lead = lead_name.split('·')[-1].strip().lower()
    return 'unpause' in t or (bool(lead) and lead in t and 'wake' in t)


try:
    p = json.load(sys.stdin)
    if p.get('tool_name') not in ('mcp__ccd_session_mgmt__send_message', 'SendMessage'):
        sys.exit(0)
    ti = p.get('tool_input') or {}
    target = str(ti.get('session_id') or ti.get('to') or '')
    text = str(ti.get('message') or '')
    cfg = os.path.expanduser(os.environ.get('CLAUDE_CONFIG_DIR') or '~/.claude')
    with open(os.path.join(cfg, 'harness/paused_sessions.json'), encoding='utf-8') as fh:
        paused = json.load(fh)
    if target in paused and not target.startswith('_'):
        name = str(paused[target])
        tagged = text.lstrip().startswith('[unpause]')
        if not (tagged and owner_allows(last_owner_prompt(p.get('transcript_path') or ''), name)):
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                'permissionDecisionReason': f'{name} is paused (paused_sessions.json). Any message wakes it and reloads its whole context. Send nothing. To wake it, the owner\'s latest prompt must say unpause (or wake and the lead name), and the message must start with "[unpause]".'}}))
except Exception:
    pass
sys.exit(0)
