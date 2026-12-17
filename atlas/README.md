# Catalogue data

[Source snapshot](snapshot.json) · [Conventions](FIELD_CONTENT_CONVENTIONS.md) · [Ingestion instructions](../BSM_ATLAS_AGENT_PROMPT.md)

On a fresh checkout, `make prepare` restores the 15 December 2026 release and verifies it against [snapshot.json](snapshot.json). This is the [manuscript snapshot](../paper/analysis/data/catalogue_snapshot.json) with 11,688 theories and 62,595 links to 31,307 papers. The command preserves existing local ingestion files, which can include more recent work.

The authoritative source has two lists: `papers` and `entries`. Papers contain versioned arXiv bibliography and an informational `extraction_status` (`not_started`, `complete` or `unresolved`; omitted legacy values default to `not_started`). Normal harvesting skips any version already in this list, irrespective of status. Valid extracted theories are normalized and written automatically; completion is not a certificate of physical consistency. A theory contains a complete `specification` and its `references`. References may include short source locators and a source-to-canonical parameter-name map. Theory names and aliases help navigation; they do not distinguish mathematical objects.

Numerical specifications use `field-content-2`. Symbolic charge families use `field-content-3`, with integer parameters and polynomial constraints. The stored numerical scalar unit is `real_module`. The machine key `copies` means multiplicity.

Each representation row has exactly four fields: `lorentz`, `reality`, `copies` and `gauge_representations`. Free-text field labels, symbols and other annotations are rejected. Theory names and paper metadata are stored separately from the mathematical specification; readable representation notation is computed for display.

The theory's `spacetime` field records 4D Poincaré or N-extended
super-Poincaré. Its component rows preserve Lorentz and gauge labels and
support an exact check of the derived supermultiplets. Review notes and
unresolved assignments are audit records. The source-based decisions in
[`spacetime_reviews.json`](spacetime_reviews.json) apply to the specific
inventory identified by their checksum. The [spacetime conventions](FIELD_CONTENT_CONVENTIONS.md#spacetime-algebra-and-field-representations)
describe how the algebra is assigned across vacua and sectors.

## Schemas and reference data

Built theories include deterministic anomaly assessments and renormalizable
parameter counts with explicit assumptions and coverage. Perturbative and
global checks are separate. See [calculated properties](DERIVED_PROPERTIES.md)
for methods, physical-count coverage and the standalone command.

`catalogue.schema.json` and `entry.schema.json` document structure; executable checks enforce cross-field mathematics and canonical storage. `reference_spectra.json` supplies the SM/MSSM display shorthand and never replaces the full inventory in a theory. `examples/` contains illustrative intake specifications, not accepted source theories.

`schema.sql` defines the relational export tables and the `entry_layers` and `entry_identity` views. The [Python package](../bsm_atlas/) implements validation, normalization, exact identities and the derived catalogue views; [tests](../tests/) check those conventions independently of the data files.

From the repository root, use `python3 -m bsm_atlas add entry.json` for a dry run and add `--write` to save a validated theory or merge its references. The same command provides `prepare` for read-only normalization, `lookup` for duplicate preflight against the built SQLite export, and `validate` for checking the authoritative source.

Run `make build` after source changes and `make check` before publication. Do not edit generated website data or downloads directly.

## Annotation definitions

`topic-keywords.json` defines the public Problems and Mechanisms navigation topics and their aliases. `topic-metadata.json.gz` freezes linked papers’ version-pinned titles and available abstracts. Website generation matches these fields deterministically, joins paper topics to theory references, and reports incomplete abstract coverage. It does not search paper bodies or infer theory applications. `problems.json`, `mechanisms.json`, `literature_baseline.json`, and the restored `literature_links.json` retain historical interpretive annotations for reproducibility; they no longer supply public topic links.

## Authors, proposals and history

Authorship is independent of mathematical identity. Each theory credits the
individual authors of its oldest associated paper. The derived JSON, CSV and
SQLite exports contain one `authors` record per normalized recorded name and one
`entry_authors` link per author–theory pair. The paper supplies the date and source
citation; it is not part of the author identity. The Authors page counts distinct
atlas theories. Atlas addition and review events stay in `contributions` and the
separate `entry_contributions` table, never in the authors directory.

Accepted theories can carry immutable `contributions` events. Use `add` with
`--contributor '{"kind":"human","name":"Your name"}'`, or an AI actor including
`provider` and `model`. `--contribution-id` makes repeated intake idempotent.
The harvesting pipelines automatically credit measured model calls at intake.
Historical catalogue addition dates remain unknown when they were not recorded;
paper authors and submission dates never substitute for that history.

Paperless suggestions live in a separate inbox. For example, wrap a specification
in an object with `id`, `name` and `specification`, then run:

```sh
python3 -m bsm_atlas.proposals propose candidate.json --actor '{"kind":"ai","name":"Research agent","provider":"openai","model":"EXACT_MODEL_ID"}'
python3 -m bsm_atlas.proposals list
python3 -m bsm_atlas.proposals accept PROPOSAL_ID --actor '{"kind":"human","name":"Your name"}' --references references.json
```

Acceptance uses the ordinary normalization and duplicate reconciliation rules and
requires references to known catalogue papers. The proposal author and reviewer
retain separate credits. Proposals are not included among accepted theories.

Earlier supported constructions become ordinary theory–paper associations and
therefore update the oldest-paper credit automatically. Retired author-run
commentary is not theory metadata. See [theory authors](ATTRIBUTION.md) for the
credit rule, author identities and separate activity history.

The [batch coordinator](../HARVESTING.md) records bibliography, extraction progress and validated theories through one serialized writer. It does not require a second agent or an approval step. Local worker responses, usage and import receipts remain separate from the authoritative catalogue and its relational schema.
