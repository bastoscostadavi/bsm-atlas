# BSM Atlas

[Explore the map](https://bsm-atlas.org/) · [Browse the list](https://bsm-atlas.org/#theories?display=list) · [Read the paper](paper/bsm-atlas.pdf) · [Download the data](#data-and-reproducibility)

[![Figure 1. Two circular maps of the Atlas showing 11,688 theories on the left and 7,646 semisimple matter spectra on the right.](paper/analysis/figures/atlas_map.png)](https://bsm-atlas.org/)

*Figure 1. The 11,688 theories on the left group into 7,646 distinct matter spectra on the right when Abelian gauge factors and their charges are omitted.*

BSM Atlas organizes four-dimensional theories beyond the Standard Model by their forces and matter. Given a gauge algebra and a set of fields, you can find papers that study the same theory, compare related theories and explore the physics questions discussed in those papers.

The [15 December 2026 release](https://github.com/bastoscostadavi/bsm-atlas/releases/tag/atlas-0c4adb264505-19162de5-gauge-matter-26-entry-review-ce6c1835b743) contains **11,688 theories** linked to **31,307 papers**. A paper can study several theories, and many papers can study the same theory. The [two-Higgs-doublet model](https://bsm-atlas.org/#theory/two-higgs-doublets) alone has 3,863 linked papers.

## Explore the Atlas

Both **Forces** and **Forces and Matter** open on the map. Select **Semisimple part only** to omit Abelian factors and their charges. The four views below use the December release.

| View | Full gauge algebra | Semisimple part only |
| --- | ---: | ---: |
| [Forces](https://bsm-atlas.org/#full-algebras) | 258 gauge algebras | 185 semisimple algebras |
| [Forces and Matter](https://bsm-atlas.org/#theories) | 11,688 theories | 7,646 matter spectra |

On the **Forces and Matter** map, select an arc to narrow the catalogue or a spike to select one theory. Switch to **List** to inspect the selection. Open a theory to see its fields, properties and references. Click the centre of the map to return to the full catalogue.

- Search [Papers](https://bsm-atlas.org/#sources) by title, author or arXiv ID. The bibliography covers 147,721 papers, including those with no linked theory.
- Browse [Authors](https://bsm-atlas.org/#authors) to find the theories credited to a researcher. The Atlas [credits each theory](atlas/ATTRIBUTION.md) to the authors of its earliest linked paper.
- **Problems** and **Mechanisms** filter theories by phrases in the titles and abstracts of linked papers. For example, browse [dark matter and thermal freeze-out](https://bsm-atlas.org/#theories?problem=dark_matter&mechanism=thermal_freeze_out). Different papers can supply the two matches. The [keyword dictionary](atlas/topic-keywords.json) defines 13 problems and 31 mechanisms.

## What counts as one theory?

The Atlas records the spacetime algebra, gauge algebra, field representations under both and their multiplicities. Papers that choose different interactions, couplings or vacua for the same specification share one theory. For example, papers on the [real singlet extension](https://bsm-atlas.org/#theory/real-singlet-z2) share a theory whether or not the singlet has a vacuum expectation value.

The Atlas uses highest-weight Dynkin labels for non-Abelian representations, writes independent Weyl fermions as left-handed fields and counts scalars as irreducible real gauge modules. A common invertible rational change of Abelian generators across all fields preserves the theory. Each symbolic charge family counts as one theory and carries its own parameter constraints. See the [conventions](https://bsm-atlas.org/#conventions) and [identity and normalization rules](atlas/FIELD_CONTENT_CONVENTIONS.md).

The **Properties** panel shows perturbative anomaly equations and counts independent Hermitian renormalizable operators before field redefinitions. When the count depends on charges, the panel gives the conditions for each additional contribution. It also explains when a calculation is unavailable. See the [calculation methods and scope](atlas/DERIVED_PROPERTIES.md).

## Data and reproducibility

The website and the manuscript census use the same 15 December catalogue, with **62,595 distinct paper–theory links**. The [release descriptor](atlas/snapshot.json) pins the source files and their checksums.

For this release, GPT-6 Luna agents extracted field inventories from arXiv papers. GPT-6.1 Terra independently checked the papers with extracted inventories and a sample of the rest. GPT-6.2 Sol reviewed disagreements. The Atlas records source locations when available and flags assumptions used to complete an inventory, such as leaving an unspecified Higgs charge free. Subsequent reviews enter the public catalogue with a new release.

| Download | Contents |
| --- | --- |
| [Source JSON](https://github.com/bastoscostadavi/bsm-atlas/releases/download/atlas-0c4adb264505-19162de5-gauge-matter-26-entry-review-ce6c1835b743/catalogue.json.gz) | Paper records, field specifications, references and any assumptions used to complete them |
| [Theory CSV](https://bsm-atlas.org/downloads/field-catalogue.csv.gz) | One row per theory, including the current property calculations |
| [SQLite database](https://bsm-atlas.org/downloads/field-catalogue.sqlite.gz) | Theories, fields, representations, papers, authors and calculated properties in [relational tables](atlas/schema.sql) |

The CSV and SQLite links above include property calculations updated since the December release. All three files use gzip compression. After decompressing the SQLite database, run this query to find the five theories with the most linked papers.

```sql
SELECT e.name, COUNT(*) AS papers
FROM entries AS e
JOIN entry_papers AS p USING (entry_id)
GROUP BY e.entry_id
ORDER BY papers DESC, e.name
LIMIT 5;
```

The [analysis guide](paper/analysis/README.md) explains how to reproduce the [census](paper/analysis/census.json) and figures in the [manuscript](paper/bsm-atlas.pdf). The [seminar slides](paper/seminar/slides.pdf) give a shorter introduction.

## Prospective applications

- [**AI phenomenology**](https://github.com/bastoscostadavi/bsm-ai-search) — Have agents propose theories, check the Atlas for prior work and compare predictions with experiment in unexplored regions of theory space.
- **Reinforcement learning** — Train an agent to choose which fields or parameters to change next, using agreement with a fixed set of measurements as its reward.
- [**Classification**](https://github.com/bastoscostadavi/bsm-foundation-model) — Train a supervised classifier on simulated measurements, with one class per theory. Small deviations across experiments may reveal a pattern when considered together.
- [**Benchmark**](https://github.com/bastoscostadavi/bsm-benchmark) — Give an AI system the field content and assumptions needed for a calculation and test whether it can reproduce a published result.

## Build and preview

Use Python 3.12+ with SQLite 3.37+, Node.js 18+ and Make on macOS or Linux. The catalogue build uses the Python standard library. To preview the site, run the following command from the repository root.

```sh
make serve
```

This restores missing sources, builds the site and serves it at [127.0.0.1:8000](http://127.0.0.1:8000). For a build without a preview server, run `make build`. Run `make check` to validate the catalogue, calculations, exports and interface.

To try a lookup after building, use the [two-Higgs-doublet specification](atlas/examples/two-higgs-doublets.json). The first command displays the normalized specification. The second finds the matching theory in the local SQLite database.

```sh
python3 -m bsm_atlas prepare atlas/examples/two-higgs-doublets.json
python3 -m bsm_atlas lookup atlas/examples/two-higgs-doublets.json
```

## Adding papers and theories

Follow the [ingestion guide](BSM_ATLAS_AGENT_PROMPT.md) to extract a complete field inventory from a versioned arXiv paper. Record any assumptions needed to complete the specification on the paper–theory link. The [catalogue schema](atlas/catalogue.schema.json) describes records and references. The [specification schema](atlas/entry.schema.json) describes the mathematical inputs. The intake command normalizes and validates each candidate, then adds a reference to a matching theory or creates a new one.

```sh
make prepare
python3 -m bsm_atlas validate
python3 -m bsm_atlas add theory.json          # Preview the proposed change
python3 -m bsm_atlas add theory.json --write  # Save it locally
```

For automated extraction, see the [harvesting and review guide](HARVESTING.md), including [worker coordination](HARVESTING.md#codex-and-claude-batches) and [source retention](HARVESTING.md#temporary-data-and-compact-completion-tracking).

### Publishing a snapshot

`make prepare` preserves existing working files. Run `python3 -B scripts/data_snapshot.py verify` to check them against the pinned release. Maintainers with an authenticated GitHub CLI can use the following command to freeze a copy of the working catalogue, build and check it with the committed code, and upload the results.

```sh
python3 -B scripts/data_snapshot.py prepare --freeze --terra-reviewed-luna --upload
```

Resume an interrupted upload with `python3 -B scripts/data_snapshot.py upload`. Commit and push the updated `atlas/snapshot.json` to publish the new catalogue through GitHub Pages. See the [website guide](website/README.md) for details on the review filter, build cache and deployment.
