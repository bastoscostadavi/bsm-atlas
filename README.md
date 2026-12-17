# BSM Atlas

[Explore the atlas](https://bsm-atlas.org/) · [Notation and conventions](atlas/FIELD_CONTENT_CONVENTIONS.md) · [Adding theories](BSM_ATLAS_AGENT_PROMPT.md)

BSM Atlas organizes theories by their **spacetime algebra, gauge algebra, and field representations and multiplicities under both**. Papers that study different vacua of the same assignment share the same theory. The Standard Model has the same assignment at zero and nonzero Higgs VEV.

The Atlas distinguishes theories by their complete gauge–matter specifications and links each theory to the arXiv papers that study it. Papers with the same specification are grouped under the same theory, even when they study different interactions. Each built theory includes [calculated anomaly checks and renormalizable parameter counts](atlas/DERIVED_PROPERTIES.md), with their assumptions and coverage stated explicitly; phenomenological viability and embeddings remain separate questions.

## One catalogue, four views

The explorer groups the same theories by:

| | Gauge algebra | Gauge algebra and matter representations |
|---|---|---|
| Semisimple part | Simple non-Abelian factors | Those factors, Lorentz representations, irreps and multiplicities |
| Full | All factors, including u(1) | The complete specification, including charges |

These are derived views, not four independently maintained tables. One can add matter first or Abelian factors first and reach the same full theories. Restricting to the semisimple part also decomposes real scalar modules correctly; it is not merely hiding charge columns.

## Precise objects

Simple algebras use canonical Cartan type and rank; non-Abelian representations use highest-weight Dynkin labels in fixed node order. Numerical u(1) charges are displayed as primitive integer columns. Lookup and ingestion identify equivalent assignments under a single invertible rational change of Abelian generators applied to every field. Four-dimensional independent Weyl fermions are all left-handed. Multiplicity counts repeated representations, not their dimensions; scalar multiplicity counts irreducible real gauge modules.

Representation records contain only schema-defined mathematical data. Field symbols and descriptive labels are not stored; theory names and paper metadata remain separate from the specification.

A theory may instead specify a symbolic charge family: integer parameters, expanded integer polynomials and explicit constraints. Parameter names are standardized to `z1,z2,...`; a family remains one theory rather than an enumeration of its members. The matcher removes the stated notation redundancies, not arbitrary reparameterizations or logically equivalent domains.

A paper may leave a Higgs charge open or define a separate sector without repeating the SM. The atlas can supply an explicit completion, retaining free charges as integer parameters. Each paper–theory link flags the exact factors, matter rows or representation cells supplied by the atlas; the writer follows those flags through normalization without changing duplicate detection. A link with no recorded assumptions counts as requiring none.

See the [conventions](atlas/FIELD_CONTENT_CONVENTIONS.md) for scalar counting, conjugation, normalization and the limits of identity matching.

## Data

The [15 December 2026 release](atlas/snapshot.json) contains **11,688 theories** and 62,595 distinct links to 31,307 papers. The bibliography lists 147,721 papers, including papers without a linked theory. The [manuscript census](paper/analysis/README.md) uses this release even as ingestion continues in the working catalogue.

Run `make prepare` after a fresh clone to restore the pinned sources under `atlas/` and verify their hashes. Existing ingestion files are preserved. Run `python3 -B scripts/data_snapshot.py verify` to check whether local inputs still match the published release.

The website derives its four browsing views and counts from this source. A compact index supports navigation. Exact theory tables, paper metadata and evidence load as needed. The site offers compressed JSON, CSV and SQLite downloads of the same snapshot.

Problems and Mechanisms are navigation topics matched in linked papers’ titles and abstracts. The public [keyword dictionary](atlas/topic-keywords.json) and frozen `atlas/topic-metadata.json.gz` reproduce these tables without model calls or full paper text. Each connection records the matching phrase and paper. Historical theory-specific judgments remain archived in `atlas/literature_links.json` and the [literature baseline](atlas/literature_baseline.json); they are not used for the website’s topic filters.

The [catalogue schema](atlas/catalogue.schema.json) describes theories and references; the [specification schema](atlas/entry.schema.json) describes the mathematical input. Executable validation also enforces normalization, exact weights, charge syntax, complete inventories and duplicate identities. Only fully specified theories are added.

## Adding papers and theories

Versioned paper TeX is retained in the local corpus. Prepared extraction texts, per-paper prompts and raw responses are temporary. Compact
completion receipts retain only the metadata, hashes, usage and ingestion targets
needed to resume without repeating paper attempts; see the
[retention policy](HARVESTING.md#temporary-data-and-compact-completion-tracking).

The catalogue grows by harvesting complete specifications from arXiv papers. Read the source, express its gauge and matter content in the atlas conventions, and reconcile it with the existing theories. An exact match gains a paper reference; a distinct specification becomes a new theory.

Follow the [ingestion instructions](BSM_ATLAS_AGENT_PROMPT.md) for paper records, theory files and source requirements. Manual theory commands normalize and validate a theory before saving it. Dry-run is the default.

```sh
python3 -m bsm_atlas add theory.json
python3 -m bsm_atlas add theory.json --write
make build
make check
```

All catalogue operations use `python3 -m bsm_atlas`. Use `validate` to check the source, `prepare specification.json` to inspect normalization, and `lookup specification.json` to find matches in the built SQLite export. These commands are read-only. Run commands from the repository root. No package installation is required.

For batches, the [paper-harvesting coordinator](HARVESTING.md) retrieves pinned full texts and assigns one paper to each isolated worker. Code normalizes, validates and automatically writes the extracted theories, merging canonical duplicates and their references. Source-supported extraction is admitted automatically; paperless speculative suggestions have a separate proposal inbox. The existing paper records store an informational `extraction_status`; normal expansion skips every recorded arXiv version before retrieval or agent dispatch, including old failures. Retries require an explicit follow-up. Run files stay private and do not add tables to the atlas.

Each theory [credits the authors of its oldest linked paper](atlas/ATTRIBUTION.md).
One author record links directly to that author's atlas theories. Additions and
reviews are separate activity history. The Authors page counts atlas theories;
`authors` and `entry_authors` are available in JSON, CSV and SQLite exports.

New extraction batches default to GPT-6.1 Sol with medium reasoning.

For expansion, the coordinator ranks unrecorded papers using INSPIRE citation metadata, verifies that their primary arXiv category is hep-ph, pins their versions, and feeds a rolling worker pool from one serial source fetcher. Completed work is retained when a run stops, and saved valid responses can be imported without another model call. See [citation-ranked expansion](HARVESTING.md#citation-ranked-expansion).

Codex and Claude Code workers share the same conventions, validator and automatic
ingester. Disjoint paper reservations prevent overlapping batches; shared locks
coordinate arXiv requests and catalogue updates. Papers retain compact extractor
provider, model and effort metadata, independently of the physics specification.
See [provider coordination and provenance](HARVESTING.md#codex-and-claude-batches).

## Build and preview

Python 3.12+ (with SQLite 3.37+) and Node.js 18+ on macOS/Linux are sufficient; no third-party Python packages are needed. Theory extraction additionally requires a current, authenticated Codex CLI; building and checking the existing catalogue does not.

See the [operator and anomaly counting methods](atlas/DERIVED_PROPERTIES.md).

```sh
make build   # restore missing sources and regenerate static chunks and research exports
make check   # validate the source, exports, mathematics and interface
make serve   # preview at http://127.0.0.1:8000
```

GitHub Actions restores the pinned sources, builds and checks the site, then publishes the static package to GitHub Pages.

To publish new data while ingestion continues, freeze a copy of the working sources with the committed code, build and check that copy, then publish its immutable data release:

```sh
python3 -B scripts/data_snapshot.py prepare --freeze --terra-reviewed-luna --upload
```

The only tracked file the command updates is `atlas/snapshot.json`. Commit and push that descriptor to deploy the new snapshot. It never replaces the live catalogue or reprocesses papers. An interrupted upload can be resumed with `python3 -B scripts/data_snapshot.py upload`; published releases are reused, never overwritten.

See [website architecture](website/README.md) for loading, cache and publication behavior and [the scale test](benchmarks/README.md) for reproducible synthetic measurements.

## Repository map

| Path | Purpose |
|---|---|
| `atlas/catalogue.json` | Authoritative working catalogue for the website and paper |
| `atlas/snapshot.json` | Immutable source and download URLs with verified checksums |
| `atlas/reference_spectra.json` | Exact SM/MSSM inventories for explicitly inherited input and presentation shorthand |
| `atlas/schema.sql` | Relational export schema |
| `bsm_atlas/` | Python package: intake, mathematical conventions, identities, projections and export |
| `tests/` | Python and JavaScript regressions, with identity fixtures |
| `website/` | Static explorer source and generated local preview assets |
| `bsm_atlas/web_bundle.py` | Content-addressed records, membership indexes and search postings |
| `scripts/check.py` | The shared local/CI verification command |
| `atlas/topic-keywords.json`, `atlas/topic-metadata.json.gz` | Public topic dictionary and version-pinned title/abstract inputs |
| `atlas/problems.json`, `atlas/mechanisms.json` | Historical interpretation definitions, retained for reproducibility |
| [Manuscript](paper/bsm-atlas.pdf) and [seminar](paper/seminar/slides.pdf) | LaTeX sources and [reproducible catalogue analysis](paper/analysis/README.md) |
