---
paths:
  - "wiki/**"
  - "raw/**"
  - "data/**"
---
# Ingest, absorb, cleanup, critic

## Ingest
One `raw/entries/{date}_{slug}.md` per meaningful chunk, with frontmatter `date`, `source`, `type`, `tags`. If a fact is not in the source, it does not exist.

## Absorb
For each entry: find the articles it touches (`tools/find.py`), read the passage before changing it (the whole page before a big rewrite), update or create articles with links both ways, and append `## [YYYY-MM-DD] absorb | what happened` to `wiki/log.md`.

## Closing ritual (before every commit)
A fact is absorbed only when it sits on every page it touches, in both directions. From the vault root:
1. `python3 tools/lint.py`: 0 broken links, 0 orphans.
2. `python3 tools/connect.py`: resolve every `GAP` line (record the fact from that page's side and link back, or decide it is passing context).
3. Add a new article's line to `wiki/_index.md`, update `wiki/log.md`, commit with `tools/safe_commit.sh`.

## Cleanup and critic
Flag contradictions, stale claims, orphans, missing articles and forced links; report them, never guess a fix. `python3 tools/critic.py` lists thin, stale and under-connected pages and open questions; act on the top of its list under absorb discipline. `python3 tools/quote_check.py --changed` checks that quoted words appear in the entry they cite. `python3 tools/brain_quiz.py` scores the brain against questions you wrote.

## Delegating a corpus
Measure it first and partition it to fit. Workers report coverage as a fraction ("read 1,847 of 1,847") and declare a shortfall before writing. Parallel workers each write one new file, no shared files, no git; the parent integrates them one at a time. Bulk reading can run on a cheaper model; the weave into the wiki runs on your best one.

## Local or cloud
Local transcription and vision first because they are free; a cloud model when quality decides. A cost rule, not a privacy rule, unless the owner says otherwise.
