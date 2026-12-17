# Luna problem mapping: full linked corpus

Frozen corpus: **2,240 papers**, **4,724 model–paper pairs**, **1,024 distinct model entries**, and **16 problems**. The catalogue snapshot has 10,043 papers; papers with no model links are outside this run.

**Run finished on 29 October 2026 at 21:40:50 UTC. All 2,240 papers have a terminal outcome; none are pending.** Processing states: `{"completed":2143,"invalid":85,"input_unavailable":12}`. Pilot receipts reused: **30**. The 97 invalid or unavailable papers have no validated scientific classifications. Final exports were generated at 2026-10-29T21:40:53.489223+00:00 and independently checked against every saved receipt; see [completion validation](completion_validation.json).

Validated completed outputs cover **4,345 model–paper pairs**, with **4,267 positive paper-specific associations** and **1,475 distinct problem–model links**. Of the positive associations, **2,830** have an explicit review flag. All outputs remain provisional machine classifications.

## Problem table

Counts include every valid `addresses` classification, including flagged evidence. Distinct model counts combine papers; one paper can support several models and problems. See [problem_models.csv](problem_models.csv) for models and supporting paper links, and [problem_links.csv](problem_links.csv) for paper-specific quotations and checks.

| Category | Problem | Models | Papers | Model–paper associations | Need review |
| --- | --- | ---: | ---: | ---: | ---: |
| Empirical incompleteness | Neutrino masses | 247 | 489 | 825 | 556 |
| Empirical incompleteness | Dark matter | 362 | 766 | 1285 | 836 |
| Empirical incompleteness | Matter–antimatter asymmetry | 92 | 277 | 390 | 259 |
| Theoretical consistency and scope | Quantum gravity | 5 | 5 | 5 | 4 |
| Theoretical consistency and scope | Ultraviolet completion | 77 | 77 | 116 | 79 |
| Naturalness problems | Higgs hierarchy | 214 | 406 | 615 | 395 |
| Naturalness problems | Strong CP | 86 | 79 | 195 | 136 |
| Naturalness problems | Cosmological constant | 4 | 6 | 6 | 6 |
| Structural and explanatory puzzles | Gauge structure | 8 | 8 | 9 | 6 |
| Structural and explanatory puzzles | Matter representations | 17 | 14 | 21 | 16 |
| Structural and explanatory puzzles | Three generations | 4 | 4 | 4 | 3 |
| Structural and explanatory puzzles | Flavor patterns | 192 | 307 | 465 | 324 |
| Structural and explanatory puzzles | Unification | 165 | 212 | 329 | 208 |
| Unsolved dynamics within an established theory | Confinement | 1 | 1 | 1 | 1 |
| Unsolved dynamics within an established theory | QCD mass gap | 0 | 0 | 0 | 0 |
| Unsolved dynamics within an established theory | Hadron structure | 1 | 1 | 1 | 1 |

## Running and checking progress

Launch from the repository root with `python3 experiments/problem-mapping-luna/launch.py --execute --workers 4`. The detached local coordinator records its PID/log and prevents idle sleep on macOS while alive; the machine must remain awake and connected. Duplicate launches are refused. After inspecting a stopped run, use the same command with `--resume`; terminal attempts are reused rather than repeated.

Read current local progress with `python3 experiments/problem-mapping-luna/run.py --status`. Regenerate exports without model calls with `python3 experiments/problem-mapping-luna/run.py --report`. The coordinator refreshes reports after each 50 terminal completions, after ten minutes when new completions exist, and when it exits. The status file updates more often, so this page can lag live progress.

## Method and interpretation

This extends the [30-paper comparison](../problem-mapping-baseline/README.md) with the same scientific prompt, sixteen-problem taxonomy, structured schema, entry payloads, source-line numbering, and evidence rules. Each fresh isolated `gpt-6-luna` worker receives a complete version-pinned paper and all of its linked models, with medium reasoning, tools/web disabled, a 500,000-token context allowance, and a 475,000-token compaction threshold. The frozen inputs and implementation hashes are recorded in [protocol.json](protocol.json).

There is one model attempt per new paper. Failed and invalid attempts remain explicit; they are not automatically retried or repaired. Identical eligible pilot jobs can be reused with provenance rather than spending another model call. Missing or unsupported full text is recorded as unresolved; an abstract is never substituted and oversized papers are never silently truncated.

`addresses` means this paper proposes, investigates, tests, or constrains the specified model in relation to the problem. It does not establish a solution or model viability. `mentions_only` records a background or differently attributed mention. `not_found` is permitted only for an identified model with usable full text; `unclear` preserves ambiguity. Omitted sparse assessments inherit the declared per-model default.

The expanded [classifications.csv](classifications.csv) contains every expected model–paper–problem row. An empty scientific status means processing has not produced a validated classification; it is never counted as `not_found`. [paper_status.csv](paper_status.csv) lists every frozen paper and its processing/source outcome.

All classifications have `provisional=True`. `needs_review=True` marks uncertainty, limited coverage, missing checks, or strict quotation/locator flags, including the identification evidence used to attribute a result. These mechanical checks assess verbatim text, quote length, line-label syntax, and proximity. They do not judge the scientific interpretation; passing checks does not constitute human validation, and a formatting flag does not establish a false scientific claim. Labels and quotations are preserved without silently filtering failures.

No scientific classifications are ingested into the catalogue or website by this experiment. Receipts, exact hashes, usage, and evidence checks are retained. The private cache retains 1,824 paper texts with raw sources and provenance until the user asks to delete them; its payload hashes passed the final integrity check. Papers removed before cache retention began are not restored. Worker prompts and event streams are compacted separately.

## Measured usage and cost estimate

- **New calls in this run:** 2198 measured attempts, $13.0885 API-equivalent estimate; usage `{"input_tokens":135705792,"cached_input_tokens":20927232,"cache_write_input_tokens":0,"output_tokens":1876336,"reasoning_output_tokens":144295}`; 21427.3 worker seconds. Attempted calls with missing usage: 0.
- **Reused pilot calls:** 30 measured attempts, $0.2403 API-equivalent estimate; usage `{"input_tokens":2277084,"cached_input_tokens":113664,"cache_write_input_tokens":0,"output_tokens":45606,"reasoning_output_tokens":3786}`; 450.4 worker seconds. Attempted calls with missing usage: 0.
- **All represented calls:** 2228 measured attempts, $13.3287 API-equivalent estimate; usage `{"input_tokens":137982876,"cached_input_tokens":21040896,"cache_write_input_tokens":0,"output_tokens":1921942,"reasoning_output_tokens":148081}`; 21877.7 worker seconds. Attempted calls with missing usage: 0.

Dollar figures sum each measured call at the frozen 2026-10-29 Luna rates: $0.10/M uncached input, $0.01/M cached input, $0.125/M cache-write input, and $0.50/M output tokens. Whole-request multipliers apply above 272,000 input tokens (2× input/cache, 1.5× output). Reasoning tokens are included in output and are not charged twice. These are API-equivalent estimates from [official model pricing](https://developers.openai.com/api/docs/models/gpt-6-luna), not invoices, subscription charges, or pilot-scaled projections.

Artifacts: [summary.json](summary.json) · [results.json](results.json) · [manifest.json](manifest.json) · [protocol.json](protocol.json) · [problems overview](problems_overview.csv) · [model links](problem_models.csv) · [paper evidence](problem_links.csv) · [all decisions](classifications.csv) · [paper status](paper_status.csv)

The active run uses a recorded [source-routing and temporary-cache extension](ACCELERATION.md). It preserves the scientific prompt, model settings and existing classifications.
