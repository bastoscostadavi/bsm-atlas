# Luna mechanism mapping: full linked corpus

Frozen corpus: **2,240 papers**, **4,724 model–paper pairs**, **1,024 distinct model entries**, and **31 user-defined mechanisms**. The catalogue snapshot has 10,043 papers; papers with no model links are outside this run.

Processing states: `{"completed":2152,"invalid":75,"input_unavailable":12,"timeout":1}`. This is a fresh classification run: no prior classifications were reused. The report was generated at 2026-11-04T18:39:07.408612+00:00 and can describe an incomplete run.

Validated completed outputs cover **4,399 model–paper pairs**, with **4,495 positive paper-specific associations** and **1,630 distinct mechanism–model links**. Of the positive associations, **2,949** have an explicit review flag. All outputs remain provisional machine classifications.

## Mechanism table

Counts include every valid `implements` classification, including flagged evidence. Distinct model counts combine papers; one paper can support several models and mechanisms. See [mechanism_models.csv](mechanism_models.csv) for models and supporting paper links, and [mechanism_links.csv](mechanism_links.csv) for paper-specific quotations and checks.

| Category | Mechanism | Models | Papers | Model–paper associations | Need review |
| --- | --- | ---: | ---: | ---: | ---: |
| Symmetry breaking and mass generation | Higgs/BEH mechanism | 428 | 972 | 1437 | 913 |
| Symmetry breaking and mass generation | Coleman–Weinberg mechanism | 38 | 57 | 76 | 56 |
| Symmetry breaking and mass generation | Dynamical symmetry breaking | 94 | 45 | 120 | 83 |
| Symmetry breaking and mass generation | Stueckelberg mechanism | 8 | 12 | 16 | 9 |
| Neutrino mass generation | Type-I seesaw | 121 | 314 | 442 | 288 |
| Neutrino mass generation | Type-II seesaw | 30 | 80 | 94 | 67 |
| Neutrino mass generation | Type-III seesaw | 10 | 23 | 28 | 16 |
| Neutrino mass generation | Inverse seesaw | 18 | 23 | 31 | 19 |
| Neutrino mass generation | Linear seesaw | 0 | 0 | 0 | 0 |
| Neutrino mass generation | Radiative neutrino mass (Zee, Zee–Babu, scotogenic examples) | 78 | 81 | 160 | 111 |
| Flavor, mixing, and CP | GIM mechanism | 39 | 49 | 66 | 39 |
| Flavor, mixing, and CP | Kobayashi–Maskawa mechanism | 28 | 49 | 75 | 49 |
| Flavor, mixing, and CP | Froggatt–Nielsen mechanism | 43 | 34 | 55 | 39 |
| Flavor, mixing, and CP | MSW mechanism | 10 | 25 | 29 | 21 |
| Flavor, mixing, and CP | Peccei–Quinn mechanism | 92 | 66 | 187 | 121 |
| Flavor, mixing, and CP | Nelson–Barr mechanism | 9 | 5 | 11 | 7 |
| Baryogenesis | Leptogenesis | 50 | 151 | 199 | 140 |
| Baryogenesis | Electroweak baryogenesis | 25 | 87 | 120 | 81 |
| Baryogenesis | Affleck–Dine mechanism | 2 | 14 | 14 | 11 |
| Baryogenesis | GUT baryogenesis | 2 | 2 | 2 | 2 |
| Baryogenesis | Akhmedov–Rubakov–Smirnov (ARS) mechanism | 3 | 23 | 27 | 23 |
| Dark matter production | Thermal freeze-out | 197 | 370 | 626 | 402 |
| Dark matter production | Freeze-in | 27 | 58 | 77 | 53 |
| Dark matter production | Misalignment mechanism | 54 | 38 | 111 | 71 |
| Dark matter production | Coannihilation | 83 | 192 | 261 | 165 |
| Dark matter production | Asymmetric dark matter | 49 | 42 | 61 | 44 |
| Hierarchy and scale generation | Dimensional transmutation | 48 | 71 | 94 | 64 |
| Hierarchy and scale generation | Little Higgs / collective symmetry breaking | 13 | 16 | 21 | 15 |
| Hierarchy and scale generation | Twin Higgs | 12 | 16 | 20 | 13 |
| Hierarchy and scale generation | Relaxion mechanism | 6 | 8 | 12 | 9 |
| Hierarchy and scale generation | Giudice–Masiero mechanism | 13 | 16 | 23 | 18 |

## Running and checking progress

Launch from the repository root with `python3 experiments/mechanism-mapping-luna/launch.py --execute --workers 16`. The detached local coordinator records its PID/log and prevents idle sleep on macOS while alive; the machine must remain awake and connected. Duplicate launches are refused. After inspecting a stopped run, use the same command with `--resume`; terminal attempts are reused rather than repeated.

Read current local progress with `python3 experiments/mechanism-mapping-luna/run.py --status`. Regenerate exports without model calls with `python3 experiments/mechanism-mapping-luna/run.py --report`. The coordinator refreshes reports after each 50 terminal completions, after ten minutes when new completions exist, and when it exits. The status file updates more often, so this page can lag live progress.

## Method and interpretation

This is a fresh experiment over the linked corpus, mapping each paper’s models against all 31 user-defined mechanisms in [mechanisms.json](mechanisms.json). It uses a dedicated mechanism prompt and schema with `mechanism_id` and `implements`; prior classification labels are not reused. Each paper is handled by one isolated Luna medium reasoning worker, with up to 16 workers running concurrently. The worker receives full text pinned to the frozen source; abstract fallback is disabled. Tools and web access are disabled. Frozen inputs and implementation hashes are recorded in [protocol.json](protocol.json).

There is one model attempt per paper. Failed and invalid attempts remain explicit; there are no automatic model retries or repairs. Reusing cached source material does not reuse classifications. Missing or unsupported full text is recorded as unresolved; an abstract is never substituted and oversized papers are never silently truncated.

`implements` means the paper proposes, investigates, tests, or constrains the specified model through the mechanism. It does not establish a solution or model viability. `mentions_only` records a background or differently attributed mention. `not_found` is permitted only for an identified model with usable full text; `unclear` preserves ambiguity. Omitted sparse assessments inherit the declared per-model default.

The expanded [classifications.csv](classifications.csv) contains every expected model–paper–mechanism row. An empty scientific status means processing has not produced a validated classification; it is never counted as `not_found`. [paper_status.csv](paper_status.csv) lists every frozen paper and its processing/source outcome.

All classifications have `provisional=True`. `needs_review=True` marks uncertainty, limited coverage, missing checks, or strict quotation/locator flags, including identification evidence used to attribute a result. These mechanical checks assess verbatim text, quote length, line-label syntax, and proximity. They do not judge scientific interpretation; passing checks does not constitute human validation. Labels and quotations are preserved without silently filtering failures.

This experiment does not write to the catalogue or website. Receipts, exact hashes, usage, and evidence checks are retained; full texts, raw sources and provenance are retained privately without expiration until the user asks for deletion. Worker prompts and event streams are compacted only after a durable receipt.

## Measured usage

- **All represented calls:** 2227 measured attempts; usage `{"input_tokens":143345357,"cached_input_tokens":22183040,"cache_write_input_tokens":0,"output_tokens":2109633,"reasoning_output_tokens":305842}`; 49674.4 worker seconds.

No dollar estimate is reported. Runtime and measured token usage are included for operational accounting; pricing is not inferred.

Artifacts: [summary.json](summary.json) · [results.json](results.json) · [manifest.json](manifest.json) · [protocol.json](protocol.json) · [mechanisms overview](mechanisms_overview.csv) · [model links](mechanism_models.csv) · [paper evidence](mechanism_links.csv) · [all decisions](classifications.csv) · [paper status](paper_status.csv)
