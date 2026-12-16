---
paths:
  - "wiki/**"
  - "raw/**"
---
# Writing the wiki

## Standard
- Read like an encyclopedia: flat and factual, no peacock words, no editorializing; attribution over assertion ("the owner decided X because Y").
- Every load-bearing claim cites its source in `raw/entries/` or `data/`, in `sources:` frontmatter or a trailing note, not mid-sentence. Cite a heavy source to the passage (`[[2026-09-12_some-entry#^an-anchor]]`); `data/` filenames stay plain text.
- A guess is labelled: `> [!question]` or `status: provisional`, never a plain sentence, and no automation keys off a provisional field. `tools/lint.py` warns on guess words outside a callout.
- Summary first: one sentence saying what the article is.
- A subtopic past about three meaningful sentences earns its own page; no empty stubs.
- Integrate, never append: rewrite the passage where the fact belongs and remove what it makes stale. After a whole-page rewrite, check that every citation and `[[link]]` the old page carried is still there.
- One paragraph is one line; the same in callouts and list items.

## Sources
- Anything the owner wrote or said goes into `raw/entries/` whole and verbatim, split by its own headings with block anchors, before any mining.
- A wiki page may state plainly what is true about a private matter without quoting a line of it; those entries carry `private: true` and stay out of every digest.
- AI notetakers: the transcript is what was said; summaries, action items, assignees and speaker labels are the tool's reading. Cite the transcript and treat a generated bullet as a lead to verify. When the transcript cannot settle who spoke, write "one of them said". "Agreed" or "priced at" stays provisional until the owner confirms it.

## Shape
- A lead of one to three short paragraphs. Headings name subjects or periods, never the date a fact arrived. Corrections, contradictions and `[!question]` callouts go in a last section, `## Notes and open questions`. At most one timeline, at the end.
- Past about 3,000 words (or 800 in one section), move the biggest sections to their own pages and leave a `Main article: [[...]]` line. Day-by-day trips are exempt.

## Frontmatter
- Every article: `type`, `updated` (YYYY-MM-DD), `sources` (list). By type: a person `relationship` (family, partner, friend, school, work, business, client, mentor, teacher, community, acquaintance), `met`, `met-where`, `born`, `lives`, `works`, `last-contact`; a project or client `state` (active, paused, done, abandoned, idea, declined; a client prospect, active, paused, churned, declined, done), `started`, `ended`, `owner-role`, `people`; an era or event `start`, `end`, `people`; a decision `decided`, `state` (holding, revisited, reversed, pending).
- Dates are quoted ISO, partial allowed (`"2024-08"`). Write a field only when the page states it, and change it in the same edit as the prose.
