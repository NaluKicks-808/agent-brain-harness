# The constitution

This vault is a second brain: a curated, interlinked, compounding wiki that an assistant compiles from the owner's own data and maintains forever. Any session working here reads this file first and obeys it. What never bends is evidence and honesty.

Replace this paragraph with one sentence saying whose brain this is and what it currently covers. A brain that claims to cover everything and covers one project will be trusted about the wrong things.

## The one idea

You are a writer, not a filing clerk. Ask "what does this mean, and how does it connect to what is already here?" Connect a new fact to every page it genuinely touches, and to no page it does not. A recurring pattern deserves its own article.

## Structure

Three layers, all permanent and queryable: sources, entries, the wiki.

- `data/`: immutable originals named `src-<what>`. Large archives stay outside the vault. Never a wikilink target; write the filename as plain text.
- `raw/entries/`: one normalized `{date}_{slug}.md` per source chunk, full text kept whole, with frontmatter (`date`, `source`, `type`, `tags`). A legal wikilink target. `.obsidian/graph.json` keeps `raw` and `data` out of the graph view, and the linter fails if that filter disappears.
- `wiki/`: compiled, cited, interlinked articles; the assistant owns it. `_index.md` lists every article. `log.md` is append-only. `_postmortems.md` holds every caught failure and the fix installed for it. Folders: people/ projects/ decisions/ events/ places/ tensions/ (unresolved value conflicts) throughlines/ (threads that cut across everything). New folders emerge from content.
- `wiki/_reminders.md` is the ONE agenda: everything the owner still has to do or asked to be reminded of, keyed by a trigger. Write to it the moment they say "remind me". No TODO files. A row that is true only until a moment carries `expires: YYYY-MM-DDTHH:MM` in its last cell, and `tools/expire_rows.py` closes it.

## Golden rules

1. The owner curates what enters `data/`; the assistant does all the upkeep.
2. Never invent. If a fact is not in a source, it does not exist. Blank beats wrong; uncited synthesis that sounds right is the failure mode.
3. Frontmatter on every article: `type`, `updated`, `sources`, plus fields by type.
4. `data/` originals are immutable. Corrections happen in `wiki/` with a note, never by rewriting history.
5. Never hard-wrap prose: one paragraph is one line.
6. A rule that fails twice becomes a gate. Log it in `wiki/_postmortems.md` and install something mechanical in the same session. If you change a rule here, change its gate too.

## Operations

- **Before you change anything under `wiki/`, `raw/` or `data/`**, run `cat .claude/rules/ingest-absorb.md .claude/rules/wiki-writing.md` from the vault root. Claude Code loads them by itself only when its Read or Edit tool touches those folders; a session that works through the shell, another app, a script or a worker brief does not get them.
- **Ingest, absorb, cleanup, critic**: `.claude/rules/ingest-absorb.md`. **Writing standard**: `.claude/rules/wiki-writing.md`.
- **Knowledge produced anywhere about an entity in this vault updates that entity's page in the same session.** A `log.md` line is a pointer, never the record.
- **Query**: answer from the wiki, not from memory.
  1. `python3 tools/find.py <keywords + synonyms>` from the vault root.
  2. Open only what it points to; on a big page, `grep -n -C2 <term> <file>`.
  3. `_index.md` only when find.py returns nothing.
  4. Cite the pages you used. A useful answer can become an article.
  5. The full layer (`raw/entries/`, `data/`) is searched with `python3 tools/deepfind.py`, when the exact words matter.
  6. "What is outstanding" is answered by `python3 tools/agenda.py`, run fresh, never from an earlier read.

## Committing

- Before every commit: the closing ritual in `.claude/rules/ingest-absorb.md`.
- Commit only with `./tools/safe_commit.sh "message" <files this session touched>`, never raw `git commit` or `git push`. `--all` is for a pass that owns the whole tree. Details: `.claude/rules/commit.md`.

## Write-back

A material change (a deploy, a merged branch, or a change outside git such as a database migration, an environment variable or a scheduled job) is written on its wiki page before the next reply that reports it, not at the end of the session. So is any automation added, changed or retired. Automation keeps its working files in its own folder, which holds machinery and indexes, never knowledge.

## Clock

Run `date` at the moment you write any date; never carry a reading forward. Resolve today, tomorrow and this week to absolute dates.
