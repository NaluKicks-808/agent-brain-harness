# Claude Code adapter

`harness init --app claude` copies three files into your project:
- `CLAUDE.md` (a short snippet; an existing file is never overwritten, a `CLAUDE.md.harness-new` is written instead, so merge it by hand). In a project with a brain, `CLAUDE.md` is the brain's constitution and init appends this snippet to it as a "Harness" section instead.
- `.claude/settings.example.json`: a SessionStart hook that injects the role card by `HARNESS_ROLE`. Copy its `hooks` block into `.claude/settings.json` to enable it. It runs `python3 .harness/hooks/role_card_hook.py` (on Windows use `python` or `py` instead of `python3`).
- `.claude/settings.lean.example.json`: the lean tools list (next section).

Launch: `harness launch manager` runs `claude "Read <BOOT.md> and follow it. You are Manager."`. Headless workers run `claude -p` with BOOT.md on stdin.

Headless Claude cannot run shell commands without permission. Decide your own policy and add it to the app entry in `.harness/harness.json`, for example `--permission-mode` (see `claude --help`). The harness does not turn permission checks off for you.

## Lean tools (optional)

Claude Code sends the model its built-in tools and their instructions in each session. Lean tools keeps the ones a team works with and turns off the rest, through `permissions.deny` in `.claude/settings.json`.

| Stays on | Why |
|---|---|
| Bash | Reading, searching, writing and running things. |
| Agent (Task), SendMessage, TaskStop | Start helpers side by side, change a running helper's task, stop one. SendMessage also reaches your other open sessions. |
| Read | Pictures and PDFs. The shell cannot show those to the model. |
| Monitor | Wait for a long job without checking it over and over. |
| WebSearch | Look something up. |
| ToolSearch | Loads connector (MCP) tools only when they are needed. Turning it off loads every connected tool's description at once, which costs far more than it saves. |

Off: Edit, Write, NotebookEdit, Glob, Grep, TodoWrite, WebFetch (use `curl`), Skill, ListAgents, and the scheduling, worktree, plugin and artifact tools.

Turn it on with `./install.sh --claude-lean`, or merge `.claude/settings.lean.example.json` into `.claude/settings.json` by hand. Restart open sessions afterwards. Uninstall, or delete those names from `permissions.deny`, to go back.

Know this before you do:
- **It applies to every Claude Code session in that folder,** not only to harness roles. Delete a name from the list to get that tool back.
- **Skills still work when you type them.** `/wtfhappened` runs as before. What stops is Claude starting a skill by itself; it can still `cat` the skill's file.
- **It narrows tools, it is not a sandbox.** The shell can still read, write and reach the network. Your permission mode still decides what runs without asking, and in the default mode Claude Code will ask you about shell commands that change files. Headless agents need a shell rule, such as `--allowedTools Bash`, which allows every shell command; use it only where you accept that.
- **Path rules mostly stop loading by themselves.** Claude Code loads `.claude/rules/*.md` when a file tool touches a matching file, and agents now work on files in the shell. So `CLAUDE.md` tells agents to `cat` the rules before they change the brain.

**Coming from version 1?** It also turned off Read, Agent (Task), SendMessage, TaskStop, Monitor and WebSearch, so a Lead could not start or redirect helpers. Run the installer again and it turns those back on, and turns nothing else off. (With `--claude-lean` it resets the whole list.) It touches only entries it added itself. Your role cards are yours, so an update never overwrites them: for the new Lead wording, compare `.harness/roles/lead.md` with `~/.agent-brain-harness/app/core/roles/lead.md`.

## extras/ (optional)

`extras/hooks` and `extras/mods` are optional Claude Code power-ups copied from a larger private setup: guard hooks (secrets, sends, messages to paused leads, old Codex models), a reply checker, and a "manager console" plugin. They are NOT needed by the harness, they assume Claude Code, and some assume a particular folder layout. Read each file before wiring it into your settings.
