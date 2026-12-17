# Source reviews, 9 November 2026

This review covers nine erroneous theories at or near the start of the full
Forces and Matter listing. It is not a scientific audit of the entire catalogue.

## Results

| Original record | Source-backed result |
|---|---|
| Scalar leptoquarks S1, R2, S3 from 2211.14172v2 | Restore the complete SM baseline and source hypercharges, then merge with existing complete theories. Total real field dimensions: 190, 196, 202. |
| Vector leptoquarks U1, V2 from 2211.14172v2 | Restore the complete SM baseline, source hypercharges and complex-vector counting, then merge with existing complete theories. Dimensions: 208, 232. No Pati–Salam completion is inferred. |
| U(1)H horizontal theory from 2402.12453v1 | Restore the extra gauge factor and quark-family charges of the unbroken phase. Preserve the other aliases, paper links and old annotations for separate re-extraction; they were merged on an erroneous SM-only identity. |
| Deflected AMSB from 1512.06715v3 | Withdraw the incomplete sector pending re-extraction. Its single-generation inventory is not the MSSM. A definite messenger inventory and the source's charge/conjugation conventions must be resolved before restoring it. |
| U(1)I3R × U(1)B-L seesaw from 1703.02471v3 | Restore spectator colour, the complete three-generation fermion inventory, RH-to-LH charge conjugation and scalar multiplicities. Merge with the existing complete model (dimension 198). |
| Scalar leptoquark S1′ from hep-ph/9307324v2 | Eq. (1), bar(uR^c)eR S1′, fixes (bar3,1,Y=1/3). Restore colour and hypercharge and merge with SM+S1 (dimension 190). |

The source locators, verified local TeX hashes, superseded theories, original
paper metadata and detached literature annotations are retained in the two
dated JSON review files. No paper has been deleted from the bibliography.
The obsolete leptoquark and seesaw URLs are retained as aliases of their
corrected complete theories. Incorrect aliases of the horizontal theory are
preserved in the review files rather than redirected to an unrelated theory.

## Reproduction and publication

The two review scripts are dry runs by default:

```sh
python3 -B scripts/review_leading_entries.py
python3 -B scripts/review_front_page_followup.py
```

`--write` applies each review once, with fingerprint guards and the shared
ingestion lock. They preserve the original records before modifying the working
catalogue and literature store. A second application refuses to overwrite the
saved review or silently alter an already-corrected inventory.

The publication source is an immutable release pinned by `atlas/snapshot.json`.
Repairing the working files does not update that release. A fresh frozen build,
successful checks, and a newly published data snapshot are required to put
these corrections on the website. The validated review snapshot is published as
[atlas-6ab84d764fc1-e83c0c6a-gauge-matter-13](https://github.com/bastoscostadavi/bsm-atlas/releases/tag/atlas-6ab84d764fc1-e83c0c6a-gauge-matter-13)
and pinned by `atlas/snapshot.json`. Its local prepared assets are under
`.build/leading-entry-review/`.

## Inverse-seesaw generation completion, 19 November 2026

`scripts/review_inverse_seesaw_generations.py` restores three SM generations
in `dcdm-inverse-seesaw` by explicit curator request. The source paper,
[2509.19596v1, Sec. 3](https://arxiv.org/html/2509.19596v1#S3), uses one
generation for simplicity and mentions the three-generation SM extension.
The six singlet Weyl fermions and one complex singlet scalar are unchanged.
The resulting spectrum has real field dimension 210, displays `R_SM`, and
sorts after SM plus a real or complex singlet scalar (185 or 186).
This completed spectrum already exists as `singlet-majoron-double-inverse-seesaw`;
the review merges its source reference there and retains the old entry URL as
an alias rather than adding a duplicate spectrum.

The script is a dry run unless passed `--write`. It guards the original
fingerprint, reconciles duplicate spectra, and preserves the superseded entry
and detached annotations in `2026-11-19-inverse-seesaw-generations.json`.
The reference locator explicitly records the generation completion. The
published correction is pinned by `atlas/snapshot.json`.

## Gauge-factor automorphism consolidation, 30 November 2026

The complete 9,091-theory working catalogue was compared modulo finite
Dynkin-diagram automorphisms applied globally to the fields of each gauge
factor. Exactly 57 duplicate pairs were consolidated, leaving 9,034 theories.
The exact-SM-algebra subset decreased from 3,954 to 3,953. This includes the
colour-conjugate copy of the SM plus three sterile neutrinos; the other matches
occur in larger gauge algebras. Numerical members of symbolic families remain
separate theories.

The [merge record](2026-11-30-gauge-automorphisms.json) lists every retained and
merged ID and its fingerprint. References, source flags, annotations, review
bindings, contribution events and old URLs are preserved. The retained
coordinate fingerprints and display specifications stay stable. The ordinary
writer and database preflight now check this additional equivalence as well.

`python3 -m bsm_atlas.consolidate_automorphisms` audits without writing;
`--write` applies a source-hash-guarded plan, saving verified original files
before the individually atomic updates. Complete catalogue validation and a
second exact orbit sweep passed, with no remaining duplicate group under this
rule. Publication follows the usual new-data-release procedure.

## SM-baseline scope withdrawals, 30 November 2026

At the curator's request, eight identified Higgsless SM-algebra inventories and
three reduced-generation SM inventories were withdrawn. The latter comprise
the two-generation seesaw, the one-generation SM with a neutral right-handed
neutrino, and the one-generation variable-hypercharge neutrino family. The
remaining symbolic hypercharge families are retained; a symbolic charge does
not exempt an inventory from the reduced-generation withdrawal.

The [withdrawal record](2026-11-30-sm-baseline-withdrawals.json) preserves the
complete removed theories, their original positions and affected annotation and
review records. Bibliography records and surviving spectra are unchanged.
Active annotations are detached and historical publication approvals are
overridden for every supported gauge-automorphism representative of each
withdrawn inventory. One- or two-generation **new sectors** added to a complete
SM are outside this withdrawal.

Reproduce with `python3 -B scripts/review_sm_baseline_scope.py` (dry run by
default); `--write` requires the original inventory fingerprints and refuses to
overwrite an earlier audit. The working totals decrease from 9,034 to 9,023
entries and from 3,953 to 3,942 theories with exactly the SM gauge algebra. A new
immutable data release is required to publish these withdrawals.

## Abelian generator changes, 10 December 2026

The working catalogue contained 1,739 fixed spectra and 550 symbolic families with at least two Abelian factors. Exact comparison found 50 groups with multiple records. Consolidating them removed 81 fixed records and seven family records, bringing the catalogue from 8,811 to 8,723 theories. The 67 repeated paper links became single associations. A second audit found no remaining matches or unresolved comparisons. The [working catalogue audit](2026-12-10-abelian-bases.json) records the rational matrices, retained IDs and original fingerprints. Former theory URLs resolve through aliases.

The [audit of the 7 December release](../../paper/analysis/data/abelian_basis_audit.json) covered a different inventory. It merged 81 redundant records in 45 equivalence classes, reducing the count from 8,085 to 8,004 theories. Two shared theories have different retained IDs in the two audits.

The [15 December release](../snapshot.json) supersedes those counts. It contains 11,688 theories and 62,595 associations with 31,307 papers.
