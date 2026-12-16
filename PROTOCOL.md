# Protocol

The file bus every agent follows. Any LLM app can take part if it can read and write files and run one command.

## Roles
- **Manager** talks to the human, splits work into jobs, sends each job to a lead. Does only small work itself.
- **Lead** owns one department. Turns a job into worker briefs, spawns workers, checks results, reports up.
- **Worker** does one job inside a stated write boundary and reports to its lead.
- **Reviewer** checks one claim in a fresh context and gives a verdict.

## Names
- Slugs: `manager`, `lead-<dept>`, `worker-<job>`.
- Titles: `Manager`, `Lead · <Dept>`, `Worker · <job>`.

## Files (all under `.harness/` in the project)
- `inbox/<slug>/*.md` unread messages. Read ones move to `inbox/<slug>/read/`.
- `jobs/<job-id>.md` the job brief.
- `handoffs/<slug>.md` notes left for the next session of that role.
- `reports/` finished reports. `sessions/<slug>/BOOT.md` your start file. `log.jsonl` event log.

## Commands
Run the harness command shown at the top of your BOOT.md.
- `send --to <slug> "text"` or `send --to <slug> --file F` writes a message. Your slug is the sender.
- `inbox <slug>` prints and marks your unread messages as read. `--keep` leaves them unread.
- `spawn worker --job <id> --brief <file>` (leads) runs a worker and returns its report.
- `status` shows unread counts, jobs, last reports.
- Brain verbs (when the project has a `wiki/`): `find <terms>`, `agenda`, `close`, `commit "msg" <files>`.

## Rules
1. The file message is the floor. Native messaging between sessions (if your app has it) is optional extra; always also write the file. A helper you started inside your own session is not another role: message it natively, no file needed.
2. Reports are at most 8 bullets: what was done, test or proof tail, what was skipped or uncertain. Give paths, not contents.
3. Stay inside the write boundary in your brief. Never edit another role's files.
4. Do not wait in the foreground for more than about 4 minutes. Run long jobs in the background and check back.
5. Never put secrets in messages, briefs or reports.
6. Ask the human only through the Manager.
7. Keep progress in files, so a restart or a compaction loses nothing.
8. Search budget: start with one search using synonyms and open only what it returns. After 3 more searches without the answer, act on what you have or say what is missing. Do not re-read what you already read.
9. Delete so it can be undone: `rm` only inside temp folders. Move anything else to the system trash, or to a dated folder the human can empty, and list it in your report. Ask before removing files the human made.

## Brain
If the project has a `wiki/` folder it has a second brain. `CLAUDE.md` is its constitution: read it first, then your role card.
1. Look things up before you ask anyone: `find <terms>` (`tools/deepfind.py` for exact words).
2. Before you change anything under `wiki/`, `raw/` or `data/`: `cat .claude/rules/ingest-absorb.md .claude/rules/wiki-writing.md`.
3. A new fact lands on its wiki page the same session.
4. What the human owes goes in `wiki/_reminders.md`, the one agenda (`agenda` prints it). Never a TODO file.
5. Handoffs, inbox and jobs stay in `.harness/`.
6. Before every commit: `close` (runs `tools/lint.py` and `tools/connect.py`), then `commit "msg" <files you edited>` (runs `tools/safe_commit.sh`).
