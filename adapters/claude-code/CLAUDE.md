## Agent harness

This project uses a Manager, Lead, Worker harness (see `.harness/PROTOCOL.md`).

- If the environment variable `HARNESS_ROLE` is set, or your first message says "Read ... BOOT.md and follow it", read that BOOT.md and follow it exactly. It holds your role card and the command to use.
- Otherwise ignore the harness unless the user asks for it.
- If this project has a second brain (a `wiki/` folder), read `CLAUDE.md` (the constitution) first, then your role card.
- Message other roles with `send`. If native cross-session messaging (SendMessage) is turned on you MAY use it too, but always also write the file message.
- When something breaks or a mistake is caught, follow `.harness/skills/wtfhappened.md` (the `wtfhappened` skill), and log it in `wiki/_postmortems.md`.
