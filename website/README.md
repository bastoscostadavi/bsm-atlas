# Static explorer

The [BSM Atlas](https://davibc.com/bsm-atlas/) is a static GitHub Pages site. Its four catalogue views share a compact index of theory names, aliases, algebra memberships and reference counts. Field tables, bibliography records and evidence are separate content-addressed chunks. No database server is needed.

Run `make build`, `make check` and `make serve` from the repository root. A fresh clone first restores the source files pinned in `atlas/snapshot.json`. Existing working files are never overwritten. Python 3.12+ and Node.js 18+ suffice.

## Loading and search

`atlas-bootstrap.js` names one immutable manifest. `atlas-store.js` loads that manifest and the catalogue and annotation membership indexes. The initial request does not fetch full theory specifications, paper titles/authors, evidence, or the bulk database.

The full Forces and Matter list initially shows names without loading theory tables. Expanding a theory loads only its theory record. References and bibliography results load 20 records per page. Opening a problem or mechanism disclosure loads just its requested evidence page and the corresponding paper metadata. Closing a disclosure does not discard its cached page. Counts and membership intersections remain available without fetching quotations.

The semisimple Forces and Matter view loads tables for its visible matter
spectra from separate core records. These tables retain Lorentz representations,
non-Abelian representations and multiplicities, with u(1) factors omitted.
Each card includes an Open theories link; theory-name lists stay hidden.

All theory tables show component fields by Lorentz representation, gauge
representation and multiplicity. Numerical tables with multiple u(1)
generators display charges in a standard basis. The specifications,
anomaly coefficients and individual paper assessments retain their
recorded bases. The Notation section explains the basis change and how
supersymmetry restricts the couplings for MSSM field content.

The Properties panel shows renormalizable operator counts for the general
component theory and perturbative anomaly equations, including cubic
coefficients, structural zeros and mixed gravitational coefficients. For charge-dependent counts,
the panel shows a starting value and the conditions for each increment.
Numeric range filters use only fixed counts. When the calculation is
unavailable the panel explains why.
Global anomaly classification is outside the explorer's scope. A shared Properties
page (`#properties`) explains calculation methods, assumptions and coverage.
Full properties travel with the theory body and share its bounded cache. Compact
anomaly statuses and available counts also appear in the bootstrap so filters
cover the whole atlas before field tables load. Filters place **Semisimple part
only** beside an **Anomaly-free** selector: **Yes** selects vanishing checked
perturbative anomalies, **No** selects a nonzero checked coefficient, and
**Not selected** includes every status, including unresolved or unavailable results.
An inclusive **Renormalizable operators** range is also available. Filter selections preserve
their values in the URL. The build derives them from the full specification, including
coverage limits and provenance. See [calculation conventions](../atlas/DERIVED_PROPERTIES.md).

Search uses precomputed word-prefix posting lists, including theory specifications and linked bibliography. Queries intersect their postings rather than scanning every paper for each theory. Search runs in a lazily started Web Worker; browsers without Workers use the same indexes on the main thread. Caches bound decoded chunks, theory bodies, paper records, evidence pages and query results. Outdated asynchronous results never replace the current view.

Every data URL includes a content hash. An open tab stays on one snapshot, including during publication. If an old chunk is no longer available, the interface asks the visitor to reload and retains the route in the URL. Network failures have retry controls.

## Builds, downloads and publication

`make build` generates static chunks under `website/data/`, a small bootstrap, schemas, and complete JSON/CSV/SQLite research exports. Generated data, bulk exports and working data stores are ignored by Git.

The source JSON and new paper–theory annotations are gzip-compressed Release assets pinned by `atlas/snapshot.json`, with compressed and uncompressed hashes and lengths. The browser links to the pinned source catalogue and matching release assets. The build serves the theory CSV and SQLite database from `downloads/` so they include the current property calculations. These downloads always cover the full catalogue.

To publish while ingestion continues:

```sh
python3 -B scripts/data_snapshot.py prepare --freeze --terra-reviewed-luna --upload
# Commit and push atlas/snapshot.json.
```

The command archives committed code, briefly locks and copies both working data files, then builds and checks the isolated copy. Ingestion continues on its original files. Assets are uploaded to a draft release before publication; uploads can be resumed with `scripts/data_snapshot.py upload`. Existing published assets are reused rather than overwritten.

`--terra-reviewed-luna` also freezes the local review registry and excludes
Luna-origin theory references without a completed Terra inventory result. Terra
corrections qualify while awaiting Sol. Theories with independent support from
other extractors remain eligible; theories left without an eligible reference
are omitted. Luna annotations retain their inventory bindings. The selection
report remains alongside the prepared assets; the live ingestion stores are
preserved. Omit the flag only for an explicitly unfiltered publication.

GitHub Actions restores and verifies those exact sources, builds, runs the checks and packages the runtime assets, schemas, vendored diagrams, static chunks and compressed public exports into `.build/site`. Worker receipts, prompts and paper text stay out of the Pages artifact. `scripts/package_site.py` rejects a package whose source hash differs from the pinned snapshot.

Navigation topics can also be refreshed through the existing **Update published
Atlas display** workflow with `refresh_topics` enabled (the default). It reuses
the latest successful main-branch publication, verifies the pinned catalogue
checksum, and runs the topic matcher tests. `scripts/refresh_published_topics.py`
then replaces only topic records and their display scripts. Scientific record
routes, theory identities, properties, paper references and search indexes remain
unchanged. This avoids repeating physics calculations for a keyword-only update.

The [synthetic scale test](../benchmarks/README.md) exercises 100,000 papers, a large catalogue, and a theory with thousands of references. It tests delivery and indexing; it does not measure scientific extraction quality or browser rendering speed.

## Deployment speed

The Pages workflow caches checked catalogue results after a successful full
build and check. Its exact key covers all tracked non-website inputs, including
the pinned snapshot, catalogue definitions, backend modules, build/check
scripts, Python tests and fixtures, dependencies and workflow policy, plus the
calculation environment. HTML, CSS,
JavaScript and JavaScript tests do not change that key; their checks run on
every deployment.

On a cache hit, `scripts/site_pipeline.py build` verifies every cached file and
source checksum, restores the pinned inputs, and regenerates the current web
bundle and downloads from the checked results. It never restores runtime code
or an old HTML page. `scripts/check.py --website` checks those results against
the cache, verifies regenerated exports, runs the build/cache regression tests,
and runs every JavaScript interface suite. It does not repeat numerical
property calculations or the already-passed full Python suite.

A missing, damaged or incompatible cache uses the normal full build and
`scripts/check.py --save-cache .build/validated-catalogue`. The cache is saved
only after every full check succeeds; website-only checks cannot certify new
results. The first deployment and changes to scientific inputs still take the
full path. A manual workflow run can select **full_check** to force it.
Existing working ingestion sources are never overwritten by cache restoration.

Deployments finish in order rather than cancelling a running full validation,
so a series of small pushes cannot keep discarding the work needed to seed
the cache. GitHub retains the latest pending deployment.

## Interface

**Conventions** (`#conventions`) has five independently expandable sections:
Notation, Theory properties, Authors, Problems and Mechanisms. All start closed;
direct links such as `#conventions/properties` open the requested section.
The other section keys are `notation`, `authors`, `problems` and `mechanisms`.
Within sections that have subsections, their headings start collapsed and use
the same **+**/**−** controls to open and close individually.
Problems and Mechanisms each explain title/abstract matching in one paragraph,
list the topics used, and link to the repository for keyword and alias details.
The old `#notation`, `#properties` and authorship-guidance links still open
the corresponding section. Theory calculation-method links open Theory properties.

Forces and Matter initially lists theory names only. Selecting a name expands
its gauge algebra, matter table, attribution and controls for properties,
references, problems and mechanisms. Selecting it again collapses the theory;
opening another theory replaces the expanded one. Field records load only for
the expanded theory. `#theory/ID` opens its overview; `?panel=references` (or
`properties`, `problems`, `mechanisms`) also opens the corresponding panel.

Matter tables show representations by their dimensions; hovering or focusing a
representation shows its Dynkin labels and Young diagram in a small card. Older
links with `notation=dynkin`, `young` or `compare` still render that notation. “Download”
opens complete dataset downloads: CSV for all groups or theories in the current
view, plus the full catalogue in JSON or SQLite. Search and filter selections
are not applied to these files; problem and mechanism annotations are excluded.

`index.html`, `field-catalogue.css` and `field-catalogue.js` implement the interface. `field-matrix.js` lays out exact derived rows. In the Python package, `presentation.py` computes readable dimensions and safe SM/MSSM shorthand, and `core_projection.py` generates all four view memberships. `representation-diagrams.js` and locally vendored SVG.js draw Dynkin and eligible A-series Young diagrams.

SM/MSSM shorthand matches the complete reference field content and the three
gauge-factor types, independently of source-specific factor names. Matching
theories initially show the baseline plus additional fields; the baseline can
be expanded to show every row. Exact charges and multiplicities must match.

Python implementation files and regression tests live in `bsm_atlas/` and `tests/`, outside this published directory.

The main navigation has two direct catalogue links: **Forces** opens all full
gauge algebras (`#full-algebras`), and **Forces and Matter** opens full theories
(`#theories`). Both open the map by default; `display=list` selects the list.
The home link opens `#theories?display=map`. **Semisimple part
only** switches either page to its semisimple projection, omitting u(1) factors.
Search, problem/mechanism selections, notation and any current grouping survive
the toggle. The two main links always reopen their complete full view, clearing
drill-down grouping while retaining search and annotation filters. Old
`#catalogue` and `#cores` URLs continue to open semisimple views.

Algebra lists sort by the semisimple part's total rank, then dimension, then its canonical Cartan signature (family letters and numeric ranks). Full algebras with the same semisimple part sort next by the number of u(1) factors; remaining ties use the group ID. The grouping CSVs preserve this order.

Matter cores and full theories use that algebra order, followed by the total real dimension of their Lorentz × gauge field representations, including multiplicities. Equal dimensions compare exact numeric Lorentz labels, gauge weights and charges, reality conventions and multiplicities; canonical symbolic metadata resolves remaining ties. The ordering is independent of theory names and source row order. It does not change canonical factor order, representation columns or identities. See the [field-content conventions](../atlas/FIELD_CONTENT_CONVENTIONS.md#browsing-order) for counting examples and the exact tie-breaking convention.

Routes include `#theories`, `#catalogue`, `#full-algebras`, `#algebra/<id>`, `#full-algebra/<id>`, `#cores`, `#core/<id>` and `#theory/<id>`. `#atlas`, `#notation` and `#sources` explain the catalogue, its conventions and its bibliography. Theory details show the papers studying that specification.

A direct theory link (`#theory/<id>`, as used by the Authors and Papers pages)
shows that theory alone, expanded. Theory links inside a drilled-down list keep
their context.

Each theory has an **Attribution** button alongside its other panels. It shows
its oldest linked paper's authors, the paper date and source link. Atlas addition
and review history is separate from literature credit. Direct links can use
`#theory/ID?panel=attribution`. The Download menu includes **Authors · CSV** and
**Theory authors · CSV** alongside the SQLite database.

Each full theory has one References toggle showing the number of linked papers. It opens the linked titles, authors and arXiv URLs in oldest-first order, 20 references per page. Paper IDs remain internal keys, not visible labels. The paper browser and filters use the same chronological order.

The Papers page opens with an empty bibliography search. Submit a title, author or arXiv identifier, optionally narrowed by first-submission year; a year alone also works. Results appear only after searching, with 20 papers per page, fetched independently of the rest of the bibliography. Each result links to arXiv and lists direct links to its associated atlas theories under a disclosure. Search words are case- and accent-insensitive prefixes; multiple words are intersected. Theory searches also index their linked bibliography. Explicit algebra expressions such as `su(5)` select matching recorded factors. Searches and pagination can be shared through `#sources?search=...&year=...&page=...`; these controls are independent of the theory catalogue filters.

The **Authors** page sits beside Papers at `#authors`. It loads a separate name
directory on demand, with accent-insensitive prefix search and 20 names per page.
Each author links to their atlas theories, with the source paper and date. The
page contains the searchable directory, theory counts and download links;
individual profiles list the author's theories and supporting papers.
The authorship convention is explained at `#conventions/authors`; the previous
`#authors?about=entry-authors` link redirects there.
Direct profiles use `#author/<id>?page=...`; directory searches use
`#authors?search=...&page=...`. Neither view loads field bodies or the bibliography.

Dates use the first-submission month encoded in the [arXiv identifier](https://info.arxiv.org/help/arxiv_identifier.html). Papers are ordered by month, then by sequence number within an archive; cross-archive ties use a deterministic archive order. Dates are displayed with month precision.

The website shows only complete specifications. Its dimension labels and diagrams are presentation aids; exact Dynkin labels, Lorentz irreps, multiplicities and typed charges remain the stored objects.

GitHub Actions restores the pinned input snapshot, builds and checks all exports, and publishes the package from `.build/site`. Reading new arXiv papers and adding their specifications is a separate ingestion step. A local ingestion update does not change the public snapshot until a new data release and descriptor are published.

## Map display

Forces and Forces and Matter each offer a **Map · List** switch. The map is the
default for `#full-algebras` and `#theories`; `display=map` also selects it explicitly.
Use `#full-algebras?display=list` or `#theories?display=list` for the lists.
The two main navigation links open the map, retaining search and topic filters.
Direct `#theory/<id>` links open the theory details in the list.
The map draws every theory as one equal wedge: rings partition
the same angular order by semisimple algebra, full gauge algebra and
(full algebra, matter core) cells, whose theories differ only in u(1) charges.
Forces shows only the algebra rings. With **Semisimple part only**, u(1) factors
are omitted on both pages: the semisimple ring absorbs the full-algebra band and,
on Forces and Matter, matter cells are semisimple matter spectra and theory spikes
are omitted; Forces and Matter adds the matter ring, shaded by the
log of the real matter dimension over 10²–10⁴, and spikes whose length is the log
of linked papers, coloured by the oldest paper's year. Rank colours use one
sequential scale in both algebra rings.

Search, filters and drill-down apply: matching wedges keep their colours in every ring,
the rest fade, and tooltips count how many of an arc's theories match. Clicking an arc drills down without leaving the
map (a matter cell selects all theories sharing its semisimple matter); clicking a spike narrows the selection to that theory and lights its whole chain (`pin=<id>`).
Switching to **List** shows only the selected theory, and reloading preserves the selection.
Click the spike again to clear that selection. Clicking the map's empty centre
restores all theories, clearing search, filters and drill-down grouping; Escape
does the same while the map has keyboard focus. `atlas-map.js` derives the partition from
the bootstrap memberships; the build adds only a compact per-theory list of years
and matter dimensions (`manifest.map`), fetched when a map is first shown. The old
`#map` route opens `#theories?display=map`. Pinch or ⌘/Ctrl-scroll zooms;
double-click zooms in or resets.

## Problems and mechanisms

The main navigation no longer has standalone Problems or Mechanisms pages.
Their descriptions are in Conventions; theory browsing uses the searchable,
category-grouped selectors inside catalogue Filters. Selecting several terms
retains only theories linked to every selected term. The mechanism layer includes all 31 definitions; the
problem layer retains its 13 visible definitions, omitting the established-theory
dynamics category from the original experiment.

Theory panels show the matching papers as title links, grouped by topic.
Matching rules appear in Conventions, with keyword and alias lists in the repository; theories show no
matched-phrase reports, excerpts, interpretation claims or review flags.
Paper references are fetched only when their disclosure is opened and paginated by at
most 20 paper matches and a target byte budget per page. Theory details offer
separate Problems and Mechanisms buttons. Coverage remains recorded in the
underlying metadata. `#theory/<id>?panel=mechanisms` opens the mechanism
evidence directly; the existing Problems panel and old single-problem URLs remain
supported. Bare `#problems` and `#mechanisms` links open their Conventions
sections. Old links carrying selections open the same selections in Forces and
Matter; `#problems?about=layer` opens the Problems explanation.

The exporters use `bsm_atlas.topics`, `atlas/topic-keywords.json`, and the frozen
version-pinned metadata in `atlas/topic-metadata.json.gz`. The historical Luna
judgments remain archived and do not contribute to public topic membership.
All linked theories inherit a paper’s topic hits; the keyword may discuss another
theory or negate a mechanism. No scientific attribution is implied. Multiple
selected topics may be supported by different papers.

The Catalogue's **Filters** disclosure includes Problems and Mechanisms pickers.
All selections are intersected with each other and with the catalogue search
and the selected algebra or matter grouping. Every catalogue view uses the same
filtered theories: algebra and matter-core groups appear only when they contain a
matching theory. Selections survive drill-down, catalogue menu navigation and
shareable URLs, using repeated `problem` and `mechanism` parameters. For example:

```text
#theories?problem=dark_matter&mechanism=thermal_freeze_out&mechanism=coannihilation
```

A link requires a literal keyword match in a linked paper’s title or abstract.
Missing abstracts have incomplete coverage, while a complete search with no
matches creates no links. There are no scientific classifications or review
flags in this navigation layer.

These tables are separate from the structural catalogue and its downloads.
The local exports `problem-data.js` and `mechanism-data.js` are generated from
`atlas/topic-keywords.json` and `atlas/topic-metadata.json.gz`. Historical
Luna judgments remain archived and are not merged into these assets. The public
site receives membership/count indexes and demand-loaded paper references.
Refresh all website data with `make build`, or rebuild the topic tables with:

```sh
python3 -B scripts/build_problem_preview.py
python3 -B scripts/build_mechanism_preview.py
make build
```

Both exporters join matches only to current theory references and ignore metadata
for a different arXiv version. Each supports `--check` for verification without
rewriting its asset. `make check` verifies that both assets match their frozen
keyword and metadata inputs and tests matching passages,
multiple-selection intersections, catalogue integration, routes and controls.
`make serve` previews the site locally. GitHub Pages publishes the website through
the existing workflow; no server-side runtime is needed.
