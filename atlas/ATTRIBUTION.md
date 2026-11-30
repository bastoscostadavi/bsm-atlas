# Entry authors

Each entry credits the authors of its oldest associated paper. The source of
truth is the entry’s `references` and the corresponding `papers` bibliography
in `catalogue.json`. This is bibliographic credit, not a separate claim of
exhaustive historical priority.

Earlier constructions established during source investigation are ordinary
entry–paper associations. Background or inaccessible references are not added
without support for the entry. A compact `inventory_witness` on a corrected
reference records the matching inventory fingerprint and assessor; it contains
no model commentary. Current source exclusions still take precedence.

Publications without a pinned arXiv version have an empty `arxiv`, an HTTPS
`url`, a `date` and `date_precision`. This includes historical journal papers.
Known individual author names can be supplied as `author_names`. ArXiv-only
papers use the submission month encoded in their identifier when no explicit
bibliographic date is recorded. No submission day or atlas addition date is
inferred.

The generated `author_credit` contains only `paper_id`, `authors`, `date`,
`date_precision`, `title` and `url`. Normalized `authors` and `entry_authors`
exports use the role `paper_author`. Separate contribution events can still
record who proposed, added or reviewed an entry in the atlas.

The website displays the authors, paper date and source link once. There are no
model-assessment paragraphs, review-status labels or origin-trail panels.
The entry CSV exposes `authors`, `author_paper_id`, `paper_date`,
`paper_date_precision` and `paper_url`.

The author-run Luna/Terra commentary, raw responses, receipts, source caches
and temporary author publication folders have been removed from the working
atlas. `authorship-policy.json` prevents historical snapshots from restoring
those retired author stores. Inventory extraction/review records and the
mathematical catalogue are separate and are retained.
