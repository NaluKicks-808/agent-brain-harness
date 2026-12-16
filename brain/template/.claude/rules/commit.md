---
paths:
  - "tools/**"
  - ".gitattributes"
  - "wiki/log.md"
  - "wiki/_reminders.md"
---
# Commit machinery

- `tools/safe_commit.sh` takes a lock, pulls in what other sessions pushed, refuses conflict markers, runs the pre-commit gates, commits and retries the push. With no `origin` remote it only commits. The lock heals itself if a session dies holding it.
- Name only the files this session touched, so no commit carries work its session never opened.
- `wiki/log.md` merges with `merge=union`; `wiki/_reminders.md` through `tools/ledger_merge.py` (rows added at the same spot by both sides are kept; any other conflict keeps its markers). No other file joins those rules.
- `--no-verify` needs a reason; the script writes the reason and the accepted findings into `wiki/log.md`.
- Never `git stash pop` another session's stash.
