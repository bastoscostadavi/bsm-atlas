# Authors and history

The literature attribution store `attributions.json` is independent of the
mathematical catalogue and its contribution history. Each record binds an entry
ID to its exact canonical specification fingerprint. A changed inventory does
not inherit an old attribution.

## Oldest-paper protocol

The first-pass protocol is `oldest-paper-priority-2`. Each entry receives an isolated
model turn inspecting **only its oldest associated paper**, in its exact recorded
version. `earliest_linked_papers` contains that one paper. First-submission month
and deterministic arXiv order identify the oldest link. No younger-paper fallback
or automatic reading of cited earlier work is permitted.

The model checks the exact inventory against that paper and records a
`priority_check` decision:

- `self_proposed`: the paper proposes the inventory and does not attribute its
  proposal to earlier work. Credit that paper's authors and first-submission
  month. The website labels this **Proposed in oldest linked paper**; it is not a
  claim that all earlier literature has been searched.
- `cites_earlier`: the paper attributes the proposal to earlier work. Mark the
  entry `needs_investigation`, preserve the citation, bibliography details,
  locator and supporting quotation, and assign no proposer credit.
- `uncertain`: the oldest paper does not establish a sufficiently clear proposal
  or its exact inventory. Mark `needs_investigation` and assign no proposer credit.
- `source_unavailable`: that exact-version source cannot be read. Mark
  `needs_investigation`; do not substitute a younger paper or assign its authors.

`priority_check` also records `checked_paper_id`, `checked_arxiv` and
`earlier_proposals`. Each earlier-proposal lead preserves the source's citation,
authors, title, date, URL, locator and quotation; unknown bibliographic details
remain empty. These cited author strings are research evidence, not normalized
proposer credits. Investigating those earlier papers is a separate later task.

Only a `researched` record with `decision: self_proposed` can populate
`original_proposal` under this protocol. Its `authors` is an array of individual
names, its date has month precision, and its evidence comes from the oldest
paper. The existing `original_proposal` storage key and `original_proposer` relation
role retain their machine names; the interface describes the narrower result.
Flagged or uncertain records never create proposer links, even if stale proposal
metadata is present. Earlier protocols and their documented-proposal credits are
archived and reassessed rather than automatically promoted to original priority.

Status is `pending` before processing, `researched` after a positive oldest-paper
finding, or `needs_investigation` when attribution cannot be assigned under these
rules. Legacy `unresolved` remains readable. `investigator` identifies the model
that inspected the paper, not a model proposer or an atlas contributor. An
unavailable-source result has no investigator. Machine decisions remain
provisional; quote checks verify grounding, not the historical interpretation.

## Atlas contributions and exports

Entries without a supported proposer credit use the authors of their earliest
currently associated paper as a bibliography fallback (policy
`earliest-associated-paper-1`, relation `earliest_paper_author`). This includes
entries with unresolved priority, inaccessible sources and inventory mismatches.
The fallback is labelled **Earliest associated paper** and does not assert that
the paper proposes or even matches the exact model. Research assessments remain
unchanged. Builds select the earliest actual reference by arXiv submission
chronology and preserve the metadata author names, paper URL and submission
month; they do not invent a submission day or an atlas addition date. A supported
proposal automatically supersedes the fallback. Entry CSVs expose general
`credited_authors`, `credit_role`, `credit_date` and `credit_source_url` separately
from the original-proposer fields.

Historical atlas addition dates and contributors remain unknown unless separate
contribution events establish them. Literature dates never fill atlas addition
dates. `authors` and `entry_authors` normalize supported proposer and contributor
identities, roles, dates, evidence and recording times, including the explicitly
labelled earliest-paper fallback. Human homonyms are scoped to their source publication unless
an established ORCID identifies the person. AI identities preserve provider and
model. The CSV entry export includes investigation status, priority decision,
checked paper and earlier-proposal evidence. Separate author CSVs and SQLite
provide normalized relations.

## Running and resuming

```sh
python3 -B scripts/research_attributions.py
python3 -B scripts/research_attributions.py --run --workers 4
python3 -B scripts/research_attributions.py --run --workers 16 --detach --rebuild
```

First-pass workers use complete cached exact-version sources and bounded isolated turns.
They never execute TeX or truncate paper text. The coordinator uses the existing
Codex login and shared client without creating API billing configuration. Quotes
must occur in the supplied source, with whitespace normalization only, and stay
within 24 words per paper. Rejected structured outputs remain diagnostic receipts
and do not become accepted attributions.

`output/attribution-research/receipts/` retains source hashes, model usage and
results; `status.json` tracks progress. Receipts are recovered before resuming.
Repeatable `--entry ID` restricts the queue. Explicit retry options control
reinvestigation; superseded receipts are archived by content hash. A single-writer
lock prevents concurrent research writers. SIGINT or SIGTERM stops dispatch and
checkpoints completed results. Detached runs record PID, command and log paths in
`launch.json`. Three consecutive transport failures stop new dispatch.

`--rebuild` refreshes local exports using the authoritative source and attribution
store; `exports_state` records its separate result. It never publishes the public
website. Publish through the existing snapshot process after reviewing results.

## Independent Terra review

`attribution_reviews.json` preserves a separate review of each first-pass record.
Each review binds the entry fingerprint, first-pass record hash, source hashes,
exact model and review method. The reviewer uses `gpt-6.1-terra` with medium
reasoning in isolated contexts. To investigate only flagged and uncertain cases:

```sh
python3 -B scripts/review_attributions.py --run --workers 16 \
  --routes investigate_cited reassess_uncertain recover_source --detach --rebuild
```

The route filter runs before source retrieval or model calls. Already credited
first-pass cases are excluded from this command. The reviewer reads the oldest
linked source and follows grounded origin citations through up to three hops and
eight papers. Author names, dates and titles must match supplied verified paper
metadata; metadata or secondary citations alone cannot establish credit.

Every readable primary source is scanned completely. Long text is divided into
lossless chunks; it is never cut off to fit a prompt. Missing, inaccessible or
incomplete primary sources remain explicit evidence gaps. Retained TeX archives
include extensionless main files and their bibliography. No TeX is executed.

Review decisions are `confirmed`, `corrected`, `rejected` or `needs_evidence`.
Only grounded positive decisions populate author links. A positive finding for
an entry without prior credit is a correction. Unresolved reviews suppress any
prior credit for that exact record and retain the first pass and review history.
These are model assessments, not a guarantee of exhaustive historical priority.

Local receipts and source caches remain in `output/attribution-terra/`. Publication
freezes a copy of the source stores, removes local paths and diagnostic responses,
and rebinds hashes only for reviews that already matched the original records.
The scientific quotations and original local audit records are preserved.

After a review finishes, `scripts/repair_attribution_initials.py` can audit saved
responses that failed solely because the model expanded initials in verified
author metadata. It defaults to a dry run; `--write` requires a finished run and
available writer locks. A repair uses the exact metadata names, requires a unique
complete match of surnames and initials, and rechecks the same source hashes,
paper metadata and quotations. It never repairs citation gaps or guesses missing
authors. Original responses and receipts remain in the local audit history.

## Browsing Terra research

`terra-browsing-attribution-research-1` records a single browsing research pass,
without an independent verification pass. It uses the same exact-inventory and
source-bound credit rules as the review store. It preserves whether each date is
an initial submission, publication, or inspected version date, along with the
sections actually read. A documented matching use alone does not create an
original-proposer link. The interface labels these records **Browsing attribution
research** rather than independent review.

The 100-entry pilot yielded 12 supported proposals, promoted to the local atlas
on 2026-11-28. Original responses and previous assessments are retained; literal
PDF/TeX excerpt transcriptions have a separate audit record. The remaining queue
contains 2,318 unresolved/rejected local entries, including 88 open pilot cases.
Its frozen manifest and entry checkpoints are under
`output/attribution-terra/browsing-full-20261128/`.

```sh
python3 -B scripts/browse_attributions.py \
  output/attribution-terra/browsing-full-20261128 --workers 8 --detach
```

Each entry receives an isolated, ephemeral `gpt-6.1-terra` context with live web
search enabled. Shell execution and account/app tools remain disabled. Native
web-search actions are saved in per-entry receipts; a turn with no actual
browsing is not accepted. The coordinator uses the existing ChatGPT login,
checkpoints after each entry, skips completed work, and stops dispatch after
three consecutive transport failures. `status.json` records progress and
`launch.json` records the owned background process. An explicit `--retry-failed`
requeues failed jobs. This command researches the frozen queue; it never changes
canonical author credits or publishes the website. Supported results can be
imported with the source-binding helper in `bsm_atlas.attribution_browsing`; no
second model assessment is required. A saved primary-read attestation preserves
the source URL, sections read, authors, proposal date and date basis from the
research pass. If local text was retained, its hash is checked. A web-read source
without a retained copy never receives an invented text hash or an additional
verbatim-check claim. Read-source dates and URLs remain separate from the
proposal dates and canonical publication links.


On 2026-11-29, the next 162 supported results were imported with 441 author
links. Their frozen selection and import receipt are under
`output/attribution-terra/browsing-full-20261128/imports/20261129-supported-162/`.
The first 883 failed outputs are frozen under `recovery-20261129/`: 841 can be
recovered by moving matching uses out of proposer fields or shortening only
literal quotation prefixes. Original receipts are archived by content hash.
Identity, source-binding, author/date and scientific decisions are never repaired
by guessing. The other 42 require a fresh browsing retry. Recovery itself does
not import additional proposer credits.

```sh
python3 -B scripts/import_browsing_attributions.py RUN_DIRECTORY \
  --selection SELECTION_JSON --write
python3 -B scripts/recover_browsing_attributions.py RUN_DIRECTORY --write
python3 -B scripts/browse_attributions.py RUN_DIRECTORY \
  --workers 8 --retry-failed --detach
```

The retry output schema constrains the entry ID, fingerprint and model explicitly,
and has a separate `documented_uses` array. Safe output normalization is also
applied before new results are accepted; it never changes the research decision.


The 139 additional supported findings were imported on 2026-11-29 with 364
further author links. The local atlas now has 3,809 credited entries out of
5,826. A new origin follow-up pass targets the remaining 2,017 entries: 1,200
matching uses with unresolved priority, 775 evidence gaps and 42 rejected source
attributions. The prior pass and all original responses remain intact.

```sh
python3 -B scripts/prepare_browsing_followups.py \
  --previous-run output/attribution-terra/browsing-full-20261128 \
  --output output/attribution-terra/browsing-followup-20261129
python3 -B scripts/browse_attributions.py \
  output/attribution-terra/browsing-followup-20261129 --workers 8 --detach
```

The follow-up packets include each previous result and its next concrete leads.
The frozen selection excludes credited entries and binds the source catalogue
and previous result hashes. A declared retained-text hash mismatch is an access
gap to resolve through primary-source retrieval; those bytes are not reused as
verified text. There is no independent positive-attribution verification pass.
