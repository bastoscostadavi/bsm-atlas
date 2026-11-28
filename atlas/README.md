# Catalogue data

[Published source snapshot](snapshot.json) · [Conventions](FIELD_CONTENT_CONVENTIONS.md) · [Ingestion instructions](../BSM_ATLAS_AGENT_PROMPT.md)

The working file `atlas/catalogue.json` is restored from the data release pinned in `snapshot.json` by `make prepare`. Existing local files are preserved, including ongoing ingestion. Complete data snapshots are Release assets; the repository tracks their URLs and checksums.

The authoritative source has two lists: `papers` and `entries`. Papers contain versioned arXiv bibliography and an informational `extraction_status` (`not_started`, `complete` or `unresolved`; omitted legacy values default to `not_started`). Normal harvesting skips any version already in this list, irrespective of status. Valid extracted entries are normalized and written automatically; completion is not a certificate of physical consistency. An entry contains a complete `specification` and its `references`. References may include short source locators and a source-to-canonical parameter-name map. Entry names and aliases help navigation; they do not distinguish mathematical objects.

Numerical specifications use `field-content-2`. Symbolic charge families use `field-content-3`, with integer parameters and polynomial constraints. The stored numerical scalar unit is `real_module`. The machine key `copies` means multiplicity.

Each representation row has exactly four fields: `lorentz`, `reality`, `copies` and `gauge_representations`. Free-text field labels, symbols and other annotations are rejected. Model names and paper metadata are stored separately from the mathematical specification; readable representation notation is computed for display.

## Schemas and reference data

Built entries include deterministic anomaly assessments and renormalizable
parameter counts with explicit assumptions and coverage. Perturbative and
global checks are separate. See [calculated properties](DERIVED_PROPERTIES.md)
for methods, physical-count coverage and the standalone command.

`catalogue.schema.json` and `entry.schema.json` document structure; executable checks enforce cross-field mathematics and canonical storage. `reference_spectra.json` supplies the SM/MSSM display shorthand and never replaces the full inventory in an entry. `examples/` contains illustrative intake specifications, not accepted source models.

`schema.sql` defines the relational export tables and the `entry_layers` and `entry_identity` views. The [Python package](../bsm_atlas/) implements validation, normalization, exact identities and the derived catalogue views; [tests](../tests/) check those conventions independently of the data files.

From the repository root, use `python3 -m bsm_atlas add entry.json` for a dry run and add `--write` to save a validated entry or merge its references. The same command provides `prepare` for read-only normalization, `lookup` for duplicate preflight against the built SQLite export, and `validate` for checking the authoritative source.

Run `make build` after source changes and `make check` before publication. Do not edit generated website data or downloads directly.

## Authors, proposals and history

Authorship is independent of mathematical identity. The derived JSON and SQLite
exports contain `authors` and the many-to-many `entry_authors` relation. Each link
has a role (`original_proposer`, legacy `literature_proposer`, `atlas_proposer`,
`atlas_adder` or `reviewer`), a
date with its precision, evidence, and the time the attribution was recorded.
Human authors may have an ORCID; AI authors retain their provider and exact model
identifier. Unidentified literature authors are scoped to their source paper;
matching names in different papers are not automatically merged into one person.
The build also writes `authors.csv` and `entry-authors.csv`.

Accepted entries can carry immutable `contributions` events. Use `add` with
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
retain separate credits. Proposals are not included among accepted models.

The separate `attributions.json` layer binds literature investigations to the
exact entry fingerprint. Workers inspect only the oldest associated paper. They
credit its authors when it proposes the exact inventory without attributing the
proposal to earlier work. A cited earlier proposal instead produces an explicit
`needs_investigation` flag with citation evidence and no proposer credit. See [the research protocol](ATTRIBUTION.md)
for the per-entry worker command and resumable receipts. A changed specification
does not inherit an old attribution.

The [batch coordinator](../HARVESTING.md) records bibliography, extraction progress and validated model entries through one serialized writer. It does not require a second agent or an approval step. Local worker responses, usage and import receipts remain separate from the authoritative catalogue and its relational schema.
