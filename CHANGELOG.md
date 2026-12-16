# Changelog

## 2.0.0 (2026-12-16)

Version 1's lean tools turned off every built-in tool but the shell and ToolSearch. That was cheap for one agent working alone, and it broke the team: a Lead could not start a helper inside its own session, change a running helper's task, or message another session.

- **Lean tools now keep what a team needs:** Agent, SendMessage, TaskStop, Monitor, Read (pictures and PDFs) and WebSearch, next to the shell and ToolSearch.
- **Updating fixes an older install.** Run the installer again. If you had lean tools on, it turns those tools back on. It removes only entries it added itself. A plain update never turns off again a tool you took off the list; running it with `--claude-lean` resets the list to the full default.
- **The Lead card** says when to use native helpers: parallel work inside one job, and redirecting a helper instead of starting it over.
- **Deleting can be undone.** A new protocol rule: outside temp folders, files go to the trash or a dated folder and are listed in the report. In our own tests, agents on the shorter instructions had started deleting files for good.
- **Safer installer.** Settings are swapped in whole, so an interrupted write cannot leave half a file. The install record is saved with them. Uninstall takes out only its own entries, and keeps its record if it could not read your settings.
- **Updating a project you already have.** The installer never overwrites files in your project, so it keeps its version 1 protocol and Lead card. If you have not edited them, copy the new ones in from your project folder:

  ```bash
  cp ~/.agent-brain-harness/app/PROTOCOL.md .harness/PROTOCOL.md
  cp ~/.agent-brain-harness/app/core/roles/lead.md .harness/roles/lead.md
  ```

- Tests now fail if lean tools ever turns off a tool the team needs.

## 1.0.0 (2026-12-15)

Shorter role cards, optional lean tools for Claude Code, reviewer step, pre-push gate.
