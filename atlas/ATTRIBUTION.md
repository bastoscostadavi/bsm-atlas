# Theory authors

Each theory credits the authors of its oldest associated paper. The source of
truth is the theory’s `references` and the corresponding `papers` bibliography
in `catalogue.json`. This is bibliographic credit, not a separate claim of
exhaustive historical priority.

Earlier constructions established during source investigation are ordinary
theory–paper associations. Background or inaccessible references are not added
without support for the theory. A compact `inventory_witness` on a corrected
reference records the matching inventory fingerprint and assessor; it contains
no theory commentary. Current source exclusions still take precedence.

Publications without a pinned arXiv version have an empty `arxiv`, an HTTPS
`url`, a `date` and `date_precision`. This includes historical journal papers.
Known individual author names can be supplied as `author_names`. ArXiv-only
papers use the submission month encoded in their identifier when no explicit
bibliographic date is recorded. No submission day or atlas addition date is
inferred.

The generated `author_credit` contains only `paper_id`, `authors`, `date`,
`date_precision`, `title` and `url`. Normalized `authors` and `entry_authors`
exports contain only literature authors. There is one author record per normalized
recorded name, shared across papers, and one link per author–theory pair. Unicode
and whitespace are normalized; initials, spelling variants and homonyms are not
resolved automatically. The source paper is evidence on the link, not part of
the author identity. Existing public author profile URLs remain stable.

The SQLite tables are `authors(author_id, name, orcid)` and
`entry_authors(entry_id, author_id)`, with the latter pair as its primary key.
JSON author records use `id` instead of `author_id`. The export schema is
`bsm-atlas-export-2`; CSV uses the corresponding SQLite column names. Source
dates and URLs are stored on `papers`, not repeated on each author link.
There are no legacy `entry_attributions`, `entry_attribution_reviews` or
`publication_details` tables; publication metadata lives directly in `papers`.

Atlas contributors are excluded from these two tables and the Authors page.
Immutable `entry.contributions` events and the SQLite `entry_contributions`
table separately record who proposed, added or reviewed an atlas record. An AI
event stores its provider, exact theory, action timestamp and recording timestamp.
New measured harvesting calls record this automatically. Missing historical
actors or times are left unknown, never inferred from a paper's date.

The Authors page counts distinct atlas theories only. Each theory displays the
authors, paper date and source link once. There are no
theory-assessment paragraphs, review-status labels or origin-trail panels.
The theory CSV exposes `authors`, `author_paper_id`, `paper_date`,
`paper_date_precision` and `paper_url`.

The author-run Luna/Terra commentary, raw responses, receipts, source caches
and temporary author publication folders have been removed from the working
atlas. `authorship-policy.json` prevents historical snapshots from restoring
those retired author stores. Inventory extraction/review records and the
mathematical catalogue are separate and are retained.
