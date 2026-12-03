# Paper topics: keywords and matching rules

The agreed title-and-abstract search is implemented in `bsm_atlas/topics.py`.
The authoritative, versioned dictionary is `atlas/topic-keywords.json`.
Freeze-out is displayed as Freeze-out; its ID remains `thermal_freeze_out`
so existing catalogue filter links continue to work.

Problems and Mechanisms are navigation categories. A link means only:
**The title or abstract of at least one linked arXiv paper contains a listed phrase.** It does not mean
that the theory solves a problem, implements a mechanism, or is the particular
theory discussed in the matching passage.

## Matching rules

1. Search only the title and abstract of the exact arXiv version attached to
   the theory. Do not search the main text, captions, footnotes, appendices,
   bibliography, author lists, or affiliations. Comparisons and negated mentions
   in the title or abstract count: this is a topic index, not a scientific
   attribution. An alias must match within one field; do not form a phrase by
   joining the end of the title to the beginning of the abstract.
2. One listed phrase is enough. Each semicolon-separated phrase below is an
   alternative, not a requirement to match all phrases.
3. Ignore capitalization, normalize Unicode accents and TeX-rendered accents,
   normalize hyphens/dashes, and join ordinary line wraps. Match whole words or
   phrases, not arbitrary substrings. Support singular/plural variants listed
   below. Normalize flavor/flavour throughout. Do not stem arbitrary words.
4. For seesaw phrases, treat seesaw, see-saw, and see saw as spelling variants;
   accept type I/1, II/2, III/3, with optional connecting hyphens. For freeze-in,
   freeze-out, coannihilation, and named mechanisms, accept conventional joined,
   spaced, and hyphenated spellings. Expand only these documented variants.
5. Bare short abbreviations such as DM, DE, BAU, CW, FN, PQ, AD, ADM, FI, FO,
   and GM do not match. Use explicit phrases such as PQ symmetry or FN mechanism.
   GIM, MSW, and CKM are distinctive enough to match as whole acronyms. Acronym
   aliases are matched in uppercase in the original text, before case folding.
6. No topic is inferred from another topic or from field content. For example,
   an occurrence of axion alone does not add Peccei–Quinn, and a generic seesaw
   mention does not add Type-I. Any intentional cross-category matches must be
   written explicitly into the dictionary (e.g. leptogenesis under asymmetry).
7. Match papers once and join those results to their existing theory references.
   Save topic ID, paper ID, arXiv version, matched alias, text location, and a
   short contextual snippet, identifying whether the hit is in the title or
   abstract. Several hits in one paper still count as one
   supporting paper for that topic. Preserve all supporting paper IDs.
8. Missing or unusable title/abstract metadata is recorded as incomplete search
   coverage, never as no mentions in the missing field. Search any available
   field; a title hit still counts even if the abstract is missing.
   A paper with no matched phrase creates no topic link; record a complete
   zero-match search only if both fields were searched. A theory may have hits
   and incomplete paper coverage together.
9. A theory appears only if every selected topic occurs somewhere among its
   linked papers. Different selected topics may be supported by different
   papers. Keep this meaning visible beside the filters.

## Problems (13 existing public topics)

| ID | Display name | Proposed phrases and aliases |
| --- | --- | --- |
| neutrino_masses | Neutrino masses | neutrino mass; neutrino masses; massive neutrino; massive neutrinos |
| dark_matter | Dark matter | dark matter; dark-matter; WIMP; WIMPs; FIMP; FIMPs; weakly interacting massive particle; feebly interacting massive particle |
| matter_antimatter_asymmetry | Matter–antimatter asymmetry | baryon asymmetry; baryonic asymmetry; baryon asymmetries; matter antimatter asymmetry; baryogenesis; leptogenesis; baryon to photon ratio |
| quantum_gravity | Quantum gravity | quantum gravity; quantum gravitational; quantum theory of gravity; quantization of gravity |
| ultraviolet_completion | Ultraviolet completion | ultraviolet completion; ultraviolet completions; ultraviolet complete; UV completion; UV completions; UV complete |
| higgs_hierarchy | Higgs hierarchy | hierarchy problem; electroweak hierarchy; Higgs hierarchy; gauge hierarchy; electroweak naturalness; Higgs naturalness; electroweak fine tuning; Higgs fine tuning |
| strong_cp | Strong CP | strong CP; strong CP problem; strong CP violation |
| cosmological_constant | Cosmological constant | cosmological constant; cosmological constants; vacuum energy; vacuum energies |
| gauge_structure | Gauge structure | gauge structure; gauge group; gauge groups; gauge symmetry; gauge symmetries; origin of gauge symmetry |
| matter_representations | Matter representations | matter representation; matter representations; fermion representation; fermion representations; charge quantization; hypercharge quantization; origin of hypercharge |
| three_generations | Three generations | three generations; three fermion generations; three families; three fermion families; number of generations; number of fermion generations; number of families |
| flavor_patterns | Flavor patterns | flavor structure; flavor pattern; flavor patterns; flavor puzzle; flavor problem; flavor symmetry; flavor symmetries; fermion mass hierarchy; fermion mass hierarchies; Yukawa hierarchy; Yukawa hierarchies; fermion mass texture; fermion mass textures; quark mixing; lepton mixing; neutrino mixing |
| unification | Unification | grand unification; grand unified; grand unified theory; grand unified theories; gauge unification; gauge coupling unification; coupling unification; quark lepton unification; GUT theory; GUT theories; GUT scale |

These are topic matches, so assuming three families or discussing vacuum energy
now counts. Gauge structure will likely be common across most theories; that is
an expected consequence of its broad keywords, not evidence of an explanation
of gauge structure. Dark energy alone does not match Cosmological constant;
generic gravity, hierarchy, flavor, mass, representation, and unification are
not used as standalone keywords.

The three non-public legacy definitions (Confinement, QCD mass gap, Hadron
structure) are not reintroduced in this first draft. They can be added explicitly
if desired; the initial list preserves the 13 currently public Problems.

## Mechanisms (31 existing topics)

| ID | Display name | Proposed phrases and aliases |
| --- | --- | --- |
| higgs_beh | Higgs / BEH mechanism | Higgs mechanism; BEH mechanism; Brout Englert Higgs; Englert Brout Higgs; Higgs Kibble mechanism; Anderson Higgs mechanism |
| coleman_weinberg | Coleman–Weinberg mechanism | Coleman Weinberg; CW mechanism; CW potential |
| dynamical_symmetry_breaking | Dynamical symmetry breaking | dynamical symmetry breaking; dynamical electroweak symmetry breaking; dynamical chiral symmetry breaking; chiral symmetry breaking; technicolor; technicolour |
| stueckelberg | Stückelberg mechanism | Stueckelberg; Stückelberg; Stuckelberg |
| type_i_seesaw | Type-I seesaw | type I seesaw; seesaw type I |
| type_ii_seesaw | Type-II seesaw | type II seesaw; seesaw type II; scalar triplet seesaw; Higgs triplet seesaw |
| type_iii_seesaw | Type-III seesaw | type III seesaw; seesaw type III; fermion triplet seesaw |
| inverse_seesaw | Inverse seesaw | inverse seesaw |
| linear_seesaw | Linear seesaw | linear seesaw |
| radiative_neutrino_mass | Radiative neutrino mass | radiative neutrino mass; radiative neutrino masses; radiative generation of neutrino mass; radiatively generated neutrino mass; radiatively generated neutrino masses; loop induced neutrino mass; loop induced neutrino masses; loop generated neutrino mass; loop generated neutrino masses; Zee theory; Zee Babu; Babu Zee; scotogenic |
| gim | GIM mechanism | GIM; Glashow Iliopoulos Maiani |
| kobayashi_maskawa | Kobayashi–Maskawa mechanism | Kobayashi Maskawa; Cabibbo Kobayashi Maskawa; CKM |
| froggatt_nielsen | Froggatt–Nielsen mechanism | Froggatt Nielsen; FN mechanism; FN theory; FN theories |
| msw | MSW mechanism | MSW; Mikheyev Smirnov Wolfenstein; matter enhanced neutrino oscillation; matter enhanced neutrino oscillations; matter enhanced neutrino conversion |
| peccei_quinn | Peccei–Quinn mechanism | Peccei Quinn; PQ mechanism; PQ symmetry |
| nelson_barr | Nelson–Barr mechanism | Nelson Barr |
| leptogenesis | Leptogenesis | leptogenesis |
| electroweak_baryogenesis | Electroweak baryogenesis | electroweak baryogenesis; electro weak baryogenesis; EW baryogenesis; EWBG |
| affleck_dine | Affleck–Dine mechanism | Affleck Dine; AD baryogenesis; AD leptogenesis; AD mechanism |
| gut_baryogenesis | GUT baryogenesis | GUT baryogenesis; GUT scale baryogenesis; grand unified baryogenesis; grand unification baryogenesis |
| ars | ARS mechanism | Akhmedov Rubakov Smirnov; ARS mechanism; ARS leptogenesis; ARS baryogenesis; baryogenesis via neutrino oscillations; baryogenesis from neutrino oscillations; leptogenesis via sterile neutrino oscillations; leptogenesis from sterile neutrino oscillations |
| thermal_freeze_out | Thermal freeze-out | freeze out; freezeout; thermal relic; thermal relics |
| freeze_in | Freeze-in | freeze in; freezein |
| misalignment | Misalignment mechanism | misalignment mechanism; vacuum misalignment; axion misalignment; misalignment production; misalignment dark matter; misalignment angle |
| coannihilation | Coannihilation | coannihilation; coannihilations; co annihilation; co annihilations |
| asymmetric_dark_matter | Asymmetric dark matter | asymmetric dark matter; asymmetric DM; dark matter asymmetry; dark sector asymmetry |
| dimensional_transmutation | Dimensional transmutation | dimensional transmutation |
| little_higgs | Little Higgs / collective symmetry breaking | little Higgs; littlest Higgs; collective symmetry breaking |
| twin_higgs | Twin Higgs | twin Higgs |
| relaxion | Relaxion mechanism | relaxion; relaxions |
| giudice_masiero | Giudice–Masiero mechanism | Giudice Masiero; GM mechanism |

## Scope choices

- Search scope: agreed, title and abstract only. Main-text and bibliography
  mentions do not create links. Prefer version-pinned arXiv metadata; do not
  silently substitute the latest abstract for an older linked version.
- Freeze-out scope: bare freeze-out and thermal-relic phrases favor discovery
  and can match discussions unrelated to dark matter. The displayed topic is
  Freeze-out. No claim of thermal dark-matter production is made.
- Broad explanatory labels: Gauge structure, Matter representations, Three
  generations, and Cosmological constant now mean mentions, not explanations.
  Keep them initially and inspect how selective their filters are in a dry run.
- Acronym scope: CKM intentionally matches ordinary CKM discussions; Higgs alone
  does not match Higgs mechanism, and axion alone does not match Peccei–Quinn.

## Rebuild procedure

1. Freeze a versioned, machine-readable dictionary and the matching rules.
2. Run a deterministic dry scan and inspect representative hits and coverage.
3. Recreate paper-topic matches and derive theory-topic tables from references.
4. Simplify website text to mentions, supporting papers, and matching passages;
   remove implements/addresses claims and interpretation-review badges.
5. Disconnect the old interpretive annotation pipeline from public generation
   and monitoring. Preserve historical annotations and receipts as an archive;
   do not delete source papers, catalogue theories, or research evidence.

Terminology checks: the primary ARS paper uses the title
[Baryogenesis via neutrino oscillations](https://arxiv.org/abs/hep-ph/9803255).
The radiative theories and alternate names are illustrated in
[Non-Standard Interactions in Radiative Neutrino Mass Theories](https://arxiv.org/abs/1907.09498).
These sources check vocabulary only; the proposed links are literal text
matches and are not validated scientific attributions.
