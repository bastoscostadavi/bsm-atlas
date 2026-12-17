# Spacetime, gauge and matter conventions

Version `gauge-matter-26`, December 2026.

## Publication rule

The atlas contains complete gauge-algebra and matter specifications, obtained from papers with any permitted atlas completions stated explicitly. Read the source, normalize and validate its specification, then reconcile duplicates before adding a theory. A paper can remain in the bibliography without an associated theory.

Record the spacetime algebra, gauge algebra, and the representations and multiplicities under both for each source-defined inventory. The same rules apply when the atlas completes an independent SM-neutral sector with SM spectators. Extraction scope `gauge-matter-inventory-4` does not require a portal, a renormalizable mechanism for every mass, specified interaction coefficients, anomaly cancellation, viable phenomenology or a further UV completion. Do not invent missing new-sector matter to supply any of those.

The gauge–matter specification identifies a discrete field-content slot. Higher-dimensional operators and their Wilson coefficients are not stored as new theories and do not disqualify a fully specified inventory. SM-only operator EFTs add no BSM field content; an explicit matter extension or independent neutral sector can qualify even when its masses or phenomenology use effective operators. Do not infer missing UV fields from those operators or substitute broken-phase labels or nonlinear coordinates for unspecified linear gauge representations.

## Unextended Standard Model exclusion

The reference `R_SM` is a comparison and completion template, not a catalogue
theory. Reject any complete inventory equivalent to `R_SM`: the same
internal gauge algebra, three SM fermion generations and one Higgs doublet.
Changing interactions, gravitational terms, couplings or mass-generation
mechanisms does not qualify an unchanged inventory. This applies equally to
explicit field tables and empty `R_SM` recipes. Admission and the reviewed
publication filter enforce the complete canonical inventory comparison,
including equivalent global colour conventions. Genuine added fields or gauge
factors remain eligible; a varying symbolic charge family is not rejected
merely because one parameter choice reproduces the SM. Keep the source paper
and any separately supported BSM inventories.

## Four-dimensional scope

Atlas theories are restricted to four spacetime dimensions. Every stored matter row must have Lorentz dimension 4. Five- or higher-dimensional bulk inventories, and lower-dimensional toy theories, are out of scope even if their gauge and matter assignments are complete.

A paper involving extra dimensions remains eligible only when it explicitly specifies a separate four-dimensional effective gauge algebra and complete matter inventory. Store that source-defined 4D regime only. Do not relabel bulk spinors as 4D fields, invent a compactification, infer an unprovided zero-mode spectrum, or mix bulk and brane fields. A discussion of three generations alone is insufficient. Four-dimensional effective operators are still allowed under the existing field-content rules; operator dimension is not spacetime dimension.

If the paper supplies only an out-of-scope higher-dimensional inventory, return `skip` with the dimensional-scope reason, rather than `retry`. Keep the paper in the bibliography. Historical higher-dimensional extraction receipts and specifications remain preserved as research records and must not be republished as atlas theories.

## Source and scope

Read actual pinned arXiv field definitions, equations, tables and surrounding context. A reference may include a short page, section, equation or table locator. Abstracts alone are insufficient. Resolve source notation before ingestion; do not silently convert an ambiguous label or source misprint into a normalized fact.

Choose one regime: do not combine UV and IR spectra, bulk and brane fields, fundamental fields and dependent composites, or a linear realization and its constrained nonlinear coordinates. Gauge connections follow from the algebra and are not extra matter. Spurion backgrounds and auxiliary fields are not independent propagating rows.

An explicitly inherited SM/MSSM baseline can be expanded using the templates below. A fully specified independent SM-neutral sector can instead use the fixed SM-spectator completion: take `g_SM ⊕ g_new` and `R_SM` plus its new fields, with trivial representations and zero charges across the two sectors. The paper need not repeat or explicitly adopt the SM. Mark this as an atlas convention in the reason and source locators, not an author-stated SM completion. Keep identical-looking SM and new factors distinct. Retain nontrivial cross-charges when specified; this convention cannot turn unknown SM assignments into singlets or complete a truncated SM calculation. A source-established SM fermion extension that omits its scalar sector may use a marked minimal Higgs completion: one complex `(1,2;3)` scalar with a separate independent integer charge under each new U(1), unless the source imposes a charge relation. Do not append other unspecified new-sector fields or generations. Store genuine free-charge completions as integer-parameter families, not arbitrary numerical charge selections. Completion assumptions must be distinguished from source statements. An explicit finite benchmark can be harvested from a family; an arbitrary rank, replica count or charge substitution cannot be presented as a source-selected theory.

The authoritative source is `catalogue.json`: complete specifications and their paper references. Its JSON, CSV and SQLite exports describe the same objects.

Mathematical specifications accept only the fields defined by the schema. Each matter row contains `lorentz`, `reality`, `copies` and `gauge_representations`; free-text field labels, symbols and annotations are not stored or accepted on intake. Theory names and bibliography belong outside the specification. Factor IDs and row IDs are linking keys, not additional mathematical properties. Readable algebra and representation notation is derived from exact data for display.

## Gauge algebra

Use local compact Lie algebras and direct sums, not an inferred global gauge group or quotient:

`g_SM = su(3) ⊕ su(2) ⊕ u(1)`.

Each simple factor has a canonical Cartan family and rank, with an explicit factor ID. Normalize the low-rank algebra aliases B1=A1, D3=A3 and B2=C2, and map source weights accordingly. Repeated factors remain distinct slots. Source Sp(N) notation requires an explicit rank versus fundamental-dimension convention.

A BSM extension can retain g_SM with added matter; it need not enlarge the gauge algebra. A sector labelled su(2) alone is not the full algebra of an SM-containing theory. Only complete published theories can create an algebra category.

## Exact non-Abelian representations

Store highest-weight **Dynkin labels**, one nonnegative integer per simple root, using Bourbaki/Sage finite Cartan node numbering. Dimensions and names are derived displays, not unique identifiers. Resolve the source node convention before entering the weights.

A_r has chain nodes 1,...,r. D_r has spinor nodes r-1,r attached to r-2. For D5 use roots e1-e2,e2-e3,e3-e4,e4-e5,e4+e5. The two spinor weights are `[0,0,0,1,0]` and `[0,0,0,0,1]`; the vector10 is `[1,0,0,0,0]`, adjoint45 `[0,1,0,0,0]`, and one 126 is `[0,0,0,2,0]`. The odd-D dual swaps the two final labels. Determine the source's spinor orientation from its embedding, not dimension16 alone.

Readable A- and D-series dimensions use exact Weyl arithmetic. For odd D_r, the penultimate spinor node is unbarred and its dual barred in dimension shorthand. Exact weights remain authoritative. A-series Young diagrams use row lengths given by sums of Dynkin labels to the right. An unavailable Young display for another family does not mean that its exact representation is unknown.

The website can switch between dimensions, Dynkin labels, eligible Young diagrams and comparison. Gauge-column Dynkin diagrams describe the algebra, not an individual field representation. SVG.js is vendored locally; it draws known geometry and does not infer source assignments.

### Gauge-factor automorphisms

Inventories related by a Dynkin-diagram automorphism of a gauge factor represent
the same atlas structure. Apply each node permutation to **every matter row of
that factor simultaneously**, including scalars and fermions. Do not conjugate
individual Weyl rows independently, change chirality, or change the Lorentz
representations, charges, multiplicities or symbolic parameter domain.

For A_r (r >= 2), reverse the Dynkin-label tuple; for su(3) this exchanges
`[p,q]` with `[q,p]`, in particular 3 with bar3. For D_r (r >= 5), exchange the
two final spinor nodes. D4 admits all six permutations of its three outer nodes
(triality included). E6 has the reflection exchanging nodes 1 with 6 and 3
with 5 in the stated Bourbaki order. Other finite simple types have no
nontrivial diagram automorphism. Repeated isomorphic factors retain the
existing factor-permutation equivalence.

`bsm_atlas.gauge_automorphisms.orbit_identity` compares the existing canonical
serializations over this finite orbit and selects the lexicographically least
one as an additional reconciliation key. Ordinary numerical or symbolic
fingerprints remain bound to their stored coordinate representative, so source
evidence and display conventions do not need wholesale rewriting. Intake
checks the orbit before adding a new inventory; equivalent theories retain an
established ID and specification and combine paper references and aliases.
Assumed-part coordinates and source parameter maps are transported along the
explicit relabelling, rather than dropped or assigned to another inventory.

Thus the SM plus three sterile Weyl fermions is one theory whether the quark
doublets use 3 and the LH antiquarks bar3, or all colour representations are
simultaneously conjugated. The familiar SM orientation can remain the display
convention. Numerical members overlapping a symbolic charge family remain
permitted separate theories; this reconciliation does not identify different
symbolic domains or prove arbitrary family reparameterizations equivalent.

Audit an existing catalogue with
`python3 -m bsm_atlas.consolidate_automorphisms`; add `--write` to consolidate
proved matches under the shared source lock. The operation records the ID and
fingerprint mappings, verifies compressed backups of changed source files, and
updates paper-specific annotation/review bindings. A cheap necessary-invariant
screen avoids expensive orbit searches for singleton candidates; the screen
never establishes a match. Only the subsequent exact orbit comparison can
authorize a merge.

## Spacetime algebra and field representations

Record the four-dimensional spacetime algebra, the gauge algebra, and the
representations and multiplicities under both. These describe the field
assignment before choosing a vacuum. For example, the Standard Model has the
same assignment at zero and nonzero Higgs VEV. Symmetry breaking, soft terms,
and the route by which a source derives an inventory do not create a second
theory for the same assignment. A separately specified effective inventory
whose fields or representations change is assessed on its own.

For an ordinary theory use `{"algebra":"Poincaré"}` in the theory's
`spacetime` field. For a supersymmetric theory use
`{"algebra":"super-Poincaré","N":1}` with the appropriate number of four-dimensional
supersymmetries. Use the algebra acting on the complete assignment. For example,
an extended gauge sector coupled to an otherwise N = 1 theory gives N = 1
overall. An extended sector with ordinary SM spectators gives Poincaré
overall. Check the source regime and interactions before assigning extended
supersymmetry, since the same components can sometimes form several
supermultiplet decompositions. The complete MSSM is N = 1, including when a
source works in a softly broken MSSM vacuum.

The component inventory remains the exact specification and witness for the
derived supermultiplets. Verify gauge connections, oriented left-handed Weyl
copies and scalar real gauge modules after expanding all multiplets. An
N = 1 vector has one adjoint Weyl field per connection. An N = 1 chiral
multiplet has one Weyl field and one complex scalar in the same gauge
representation. An N = 2 vector adds an adjoint chiral multiplet to the
N = 1 vector. An N = 2 hypermultiplet combines chirals in conjugate
representations. A half-hypermultiplet has one chiral's components in a
pseudoreal representation. The CPT-complete massless gauge vector inventory
for N = 3 or N = 4 has four adjoint Weyl fields and six real adjoint
scalars. Only the source can distinguish N = 3 from N = 4 in that case.
Gauge connections are implicit in the gauge factors and auxiliary fields
are excluded from the check.

The website uses the same component field table for every theory. A row
displays the Lorentz and gauge representations and multiplicity of the
recorded fields, including gauginos. The MSSM shorthand identifies the
reference component inventory. Imposing exact N = 1 supersymmetry relates
couplings and selects a subset of the most general Lorentz- and
gauge-invariant coupling space for that inventory. R-parity is a separate
restriction in the conventional R-parity-conserving MSSM.
See [Fayet's account of the supersymmetric Standard Model](https://arxiv.org/abs/hep-ph/9912413).

Spacetime audits require a definite algebra and a complete assignment of
field representations under it. Ambiguous assignments and nonlinear
realizations outside the supported multiplet schema belong in the audit
records with source locators. The research exports preserve the reviewed
assignment and additional matter multiplets alongside the exact component
specification.

### Lorentz labels and multiplicity

In four dimensions use Spin+(1,3) field representations `(j_L,j_R)`.
**Scalar** means `(0,0)` and **Fermion** means a left-handed Weyl field
`(1/2,0)`. These are the most common types. A vector is `(1/2,1/2)`.
The labels specify covariant field representations.

Record all independent 4D Weyl fields as left-handed. Replace a right-handed
Weyl field by its left-handed charge conjugate, conjugating every non-Abelian
representation and negating every Abelian charge. A Dirac fermion contributes
two independent left-handed Weyl fields. A Majorana fermion contributes one.
Combine identical Lorentz and gauge representations using multiplicity.
Split direct sums of independent fields into separate rows. Keep conjugate
Lorentz pieces in one row when a reality condition relates them.

Archived higher-dimensional specifications retain their original B/D Lorentz labels for history and mathematical calculations. They are outside current atlas admission and publication scope. Do not convert those labels into a 4D inventory without an explicitly specified four-dimensional source regime.

**Multiplicity** counts repetitions of a Lorentz × gauge representation, not its dimension. It is stored in the `copies` field. Distinct family charges become separate rows, not an array-valued charge or identical copies.

## Scalar counting

The canonical scalar unit is one irreducible **real gauge module** (`scalar-real-modules-1`). A displayed complex highest weight R of dimension d is its representative:

- Real type: the real form has real dimension d. One source real field contributes one copy; an unconstrained source complex field contributes two.
- Complex or pseudoreal type: the underlying real module has real dimension 2d. One source complex field contributes one copy.

A neutral complex singlet is therefore two real singlet copies. A charged Higgs doublet is one underlying real module. The NMSSM singlet chiral multiplet gives two scalar copies and one LH Weyl copy. The source complex SO(10) vector10 scalar gives two real10 copies.

Source reality is established from the paper, not guessed from self-duality. Real/pseudoreal representation type uses the exact Tits/Frobenius-Schur indicator; tensor-product indicators multiply. A nonzero Abelian charge gives complex type.

A charged real scalar module can use either full gauge-conjugate representative in the displayed generator basis. Conjugate all factors together. With no Abelian charge, use the lexicographically larger full weight tuple versus its dual. Exact identity and saved provenance use the established canonical scalar orientation. Independent Weyl fermions retain their orientation.

Numerical specifications store canonical component counts and `reality: real_module`, not source container counts. A table row never uses an unresolved scalar count. Symbolic families retain source container metadata; publication requires a correct uniform real-module display or a split into uniform families, not a guessed generic count.

## Abelian charges

For each numerical u(1) column, clear denominators and divide by the gcd across the complete inventory, including fermions and scalars. Reverse the entire column when its charge of largest absolute value is negative, following Eq. (4) of [General Solution to the U(1) Anomaly Equations](https://doi.org/10.1103/PhysRevLett.123.151601). If both signs occur at the largest magnitude, use the first such row in specification order. Row order still has no effect on duplicate detection. An all-zero column stays zero, and ordinary SM hypercharge is displayed as `q=6Y`. Apply the rule to symbolic families after numerical specialization.

### Standard numerical charge tables

With the matter rows fixed in specification order, take the reduced row-echelon form of the transposed charge matrix over the rationals and transpose back. Apply the primitive integer and sign convention above to each resulting column. Keep all columns, including the zero columns for generators that act trivially on matter.

Numbered u(1) columns in the displayed component tables use this standard basis. The pinned source JSON retains the recorded coordinates. The JSON view records the change of generators in `regime.abelianBasis`. Multiply a row vector of recorded charges by `transform` to recover the displayed charges. Paper evidence and anomaly coefficients refer to their recorded coordinates. The `prepare` command also reports `charge_presentation` for numerical inputs, including specialized charge families.

### Equivalence under a change of Abelian generators

For a fixed numerical theory with Abelian algebra $\mathfrak u(1)^k$, write its charges as a matrix $Q$ with one row per distinct matter representation and one column per Abelian generator. Two assignments describe the same theory when the spacetime and gauge algebras agree and the matter rows can be matched, with multiplicities, so that

$$Q' = Q A, \qquad A \in \mathrm{GL}(k,\mathbb Q).$$

The same invertible matrix acts on **every** field. For example, the two columns $(Y,X)$ can be displayed as $(Y,X+Y)$. The Atlas records rational weights of the local gauge algebra and leaves the global charge lattice unspecified. If a primitive character lattice were part of the data, its changes of integral basis would instead belong to $\mathrm{GL}(k,\mathbb Z)$.

For a catalogue example, write $y=6Y$ and $b=3(B-L)$. The eight matter rows of `minimal-bl-pure` use $(y,b)$. The corresponding rows of `minimal-u1-r-b-minus-l-three-neutrinos` use $(y,5b-y)$. The inverse $b=(x+y)/5$ recovers the first table from the second, including the Higgs and singlet scalar.

To test a proposed row matching, compare the reduced row echelon forms of $Q^{\mathsf T}$ and $(Q')^{\mathsf T}$ over the rationals. Equality means the two sets of charge columns span the same subspace of charge assignments on the matched fields. Keep the declared $k$ in the comparison even when $Q$ has rank less than $k$. An additional generator that acts trivially on all matter still adds a gauge field.

Use the existing row equivalences in this test. Aggregate identical copies, match spacetime representations, non-Abelian weights and multiplicities under the allowed factor relabelings, and consider all admissible matchings among indistinguishable rows. A real scalar module admits either a representative or its full gauge conjugate, which reverses all its Abelian charges together. Independent left-handed Weyl rows retain their orientation. Sorting rows by the displayed charges before row reduction can give a basis-dependent answer.

Lookup and ingestion use `bsm_atlas.abelian_basis.match` to perform this comparison on normalized inventories. The matcher chooses linearly independent charge vectors from the source and searches for compatible images among the target vectors. It extends the map to the full Abelian algebra if some generators act trivially. A candidate must carry the complete source multiset of representations and copies to the target exactly. Basis-independent screening invariants narrow the search. If the search exceeds its work limit, it reports an unresolved comparison.

A match returns the ordered Abelian factor IDs and the exact rational matrix taking the source charges to the retained coordinates, along with any simple-factor, Dynkin-node and parameter relabelings. The retained theory keeps its ID, recorded basis and coordinate fingerprint. Run `python3 -m bsm_atlas.consolidate_abelian` for a read-only catalogue audit. Its report lists a matrix for each proposed merge. The `--write` option rechecks the source hash, spacetime and matches, validates the consolidated catalogue, and backs up the affected files before applying the merges.

### Symbolic charge families

Families use `field-content-3`: fixed gauge factors, non-Abelian and Lorentz representations, positive integer multiplicities, declared integer parameters and exact charge polynomials. For example, `parameters: {z1:{domain:integer}, z2:{domain:integer}}`, charge `z1**2+z2`, constraints `0<z1<z2<3`. A fixed theory has no symbolic charge parameters; this does not mean its Lagrangian has no free masses or couplings. This schema's `parameters` field is for charge families, not interaction coefficients or future EFT Wilson coefficients.

`integer-polynomial-1` permits integer literals, declared symbols, parentheses, +, -, *, and literal nonnegative powers **. Constraints are exact polynomial comparisons, conjoined with AND. No arrays, floats, undeclared symbols, arbitrary functions or eval. Parsing/expansion has explicit size/degree/coefficient limits.

Do not enumerate a family. The website displays its parameter domain and constraints on the same theory. Specialization validates the integer point, evaluates charges exactly, then applies numerical primitive normalization, scalar counting, aggregation and duplicate reconciliation. Family generator coordinates need not have a common gcd1 at every point before that specialization.

`symbolic-template-2` standardizes parameters as `z1,z2,...` everywhere in a theory. Expand each integer polynomial, collect equal monomials, discard zero coefficients, and order terms by descending lexicographic exponent tuple in that parameter order. For example, `(z1+z2)**2` becomes `z1**2 + 2*z1*z2 + z2**2`. An optional `parameter_names` map on a paper reference records source names.

Factor IDs and matter-row order are not identity data; identical rows aggregate multiplicities. Simple factors are ordered by Cartan family and descending rank, with u(1) factors last. When the combined parameter and identical-factor relabeling search has at most 4096 choices, the canonical template is the lexicographically smallest JSON serialization over all those choices. Larger families first partition parameters by rename-invariant roles in the expanded charges, constraints and aggregated matter rows, then minimize over permutations within each role class and identical factors. Existing smaller templates keep their canonical forms. If this refined search still exceeds 4096 choices, comparison is blocked explicitly. This is a resource bound, not mathematical inequivalence; no heuristic fingerprint is accepted as a match.

Constraints are retained in identity, with the same parameter renaming, expanded polynomials, split comparison chains and sorted/deduplicated comparisons. No logical domain solver is used: `z1 > 0` and `z1 >= 1` remain different templates despite defining the same integer domain. Do not drop constraints to manufacture a duplicate. Matching normalized templates reuse a theory; different templates do not prove different families of physical theories. Separate family templates can still differ by parameter shifts, nonlinear reparameterizations, overlapping domains or pointwise changes of generators.

Constraints record the source's definition of a family. Syntax validation does not certify domain nonemptiness, anomaly cancellation or physical viability.

A sufficient exact test for a change of generators across a family is a single constant $A\in\mathrm{GL}(k,\mathbb Q)$ satisfying $Q'(z)=Q(z)A$ as a polynomial identity after the same permitted row and parameter relabelings, with matching parameter domains and constraints. One can apply the numerical row-space test to coefficient matrices with one row per (field, monomial), using the union of monomials and zeros for missing terms. This certifies the change of basis even at parameter values where the charge rank drops. Agreement at sampled points alone cannot certify a family match.

Typed SQL tables `entry_parameters` and `entry_constraints` supplement the same theories. `matter_representations` separates `dynkin_json`, integer-only decimal `charge` and polynomial `charge_expression`; exactly one is present. Decimal text preserves arbitrarily large exact integer charges. The full specification is stored in `entries.specification_json`.

## SM presentation templates

Use these templates to expand matter content explicitly inherited from the SM or MSSM in a source.

The SM reference is fixed: three fermion generations and one Higgs doublet.
A one- or two-generation truncation of the visible SM is not an alternative
reference spectrum and must not be admitted as a separate complete SM
extension. Do not invent missing generations to repair it. A new or hidden
sector may have a different generation count while the visible SM remains
complete. Source-defined symbolic hypercharge families require their own
assessment; failure to match constant numerical SM charges is not by itself
an exclusion. The identified Higgsless and reduced-generation inventories
withdrawn by explicit curator instruction are recorded in
[the SM-baseline withdrawal audit](reviews/2026-11-30-sm-baseline-withdrawals.json)
and must not be restored from historical extraction approvals.

| Template | Inventory in all-LH notation, q=6Y |
|---|---|
| F_SM | Three each of Q=(3,2;1), u^c=(bar3,1;-4), d^c=(bar3,1;2), L=(1,2;-3), e^c=(1,1;6) |
| H_SM | One complex scalar (1,2;3) |
| R_SM | F_SM + H_SM; no RH neutrino |
| R_MSSM | Three chiral matter families; two Higgs chiral multiplets; adjoint gluino/wino/bino Weyl fields; replaces R_SM |

Two-Higgs-doublet models use F_SM plus two Higgs doublets, not R_SM plus two more. NMSSM uses R_MSSM plus one singlet chiral multiplet.

## Four derived browsing views

```text
Semisimple gauge part ──────────→ Full gauge algebra
          │                              │
          ↓                              ↓
Semisimple gauge–matter ────────→ Full gauge–matter
```

The upper-left view is the **semisimple part of the gauge algebra**, not a claim that the full algebra has no Abelian factors. It forgets matter and every u(1). The upper-right view restores all Abelian factors but still omits matter; its canonical key is the multiset of simple factors plus the Abelian rank, independent of generator names or matter charges. It does not specify a global group or quotient.

The lower-left view retains Lorentz irreps, non-Abelian weights and multiplicities, forgetting all u(1) factors. The lower-right view is the complete gauge-matter theory, including exact charges and symbolic metadata when applicable. Both paths select the same underlying theories; selecting a matter core and a full algebra can also intersect those groupings.

All four derive from the same complete theories. A partial sector cannot create a category. Scalar real modules are decomposed again after restriction; a charged singlet yields two real singlets when its u(1) is forgotten. A source complex vector whose restricted gauge irrep becomes real similarly supplies two real vectors. Symbolic restriction removes Abelian factors before source-field realification; it never substitutes a fictitious parameter point.

The generated SQLite caches `full_gauge_algebras` alongside the semisimple and matter-core caches. `entry_layers` joins both branches. These are reproducible projections, not additional hand-curated theory inventories. `downloads/full-gauge-algebras.csv` supplies the algebra-only view.

Identical restricted rows aggregate. Coarse grouping is not physical equivalence, symmetry breaking, a global group or an SM-embedding proof. Different interactions/global symmetries can share a full field-content theory.

## Browsing order

Algebra lists use ascending semisimple rank, semisimple dimension, and the canonical Cartan signature (family letters and numeric ranks in canonical factor order). Full algebras then compare their number of u(1) factors.

Within each algebra, matter spectra use the total **real dimension of the recorded Lorentz × gauge field representation**, including multiplicities. This is field-space dimension, not on-shell polarization counting. Gauge connections do not add matter rows. For a row of multiplicity n, complex gauge dimension d_G and complex Lorentz dimension d_L, its contribution is n × d_L × d_G times:

- 1 for `real` or `majorana` fields, imposing the recorded reality condition once;
- 2 for unconstrained `complex` or `none` fields, including independent LH Weyl fields;
- for scalar `real_module` rows, 1 when the full gauge irrep is real type, and 2 when it is complex or pseudoreal type.

In four dimensions d_L is the sum of (2j_L + 1)(2j_R + 1) over the recorded Lorentz irreps. Higher-dimensional Lorentz irreps and all simple gauge families use the exact Weyl dimension formula, in the stored Bourbaki convention. Gauge dimensions multiply across simple factors; each u(1) representation has complex dimension 1. Scalar source counts in symbolic families retain their explicit real/complex convention, so their dimension is computed without choosing a parameter point.

Thus one real singlet contributes 1, a complex Higgs doublet 4, and a LH Weyl field in a gauge representation of complex dimension d contributes 4d. The SM field representation has real dimension 184: 180 from its fermions and 4 from its Higgs. Adding a real singlet, a complex singlet, or a second Higgs doublet gives 185, 186, or 188 respectively. Restricting to the semisimple algebra preserves this dimension while the real-module multiplicities may change.

Dimension ties compare row signatures sorted in ascending order: spacetime dimension, Lorentz scheme and exact numeric Lorentz labels (with the Lorentz irreps sorted in ascending order), then gauge Dynkin labels or charges in canonical factor order, the reality label, and multiplicity. Numerical charges compare as exact numbers. Symbolic charges compare their expanded polynomial exponent/coefficient tuples in canonical parameter coordinates, listing terms in descending lexicographic exponent order; numerical charges precede nonconstant polynomials. Finally the canonical serialization, including symbolic parameters and constraints, distinguishes any remaining ties. This is a deterministic browsing convention, not a claim that equal-dimensional representations or differently constrained families are equivalent. Names, citations and hashes do not decide comparisons between distinct canonical spectra. Ordering affects the derived lists and CSVs, not the source catalogue or identity rules.

## Ingestion and identity

Use `python3 -m bsm_atlas prepare specification.json` for read-only normalization and `python3 -m bsm_atlas lookup specification.json` for duplicate preflight against the built SQLite export. `python3 -m bsm_atlas add candidate.json` validates and normalizes a full theory wrapper; `--write` saves it only after validation and duplicate reconciliation. Exact matches reuse an existing theory and combine paper links; aliases resolve to that theory. A nonmatch is not proof of a new physical theory. For `prepare --values`, use the parameter names of the supplied specification: original source names for a source candidate, or z-names for the standardized theory.

The numerical fingerprint removes row ordering/splitting, factor ordering and permutations of identical factors, primitive common u(1) rescalings/signs, and the stated scalar equivalences. Intake additionally reconciles the finite Dynkin-diagram automorphisms and [changes of Abelian generators](#equivalence-under-a-change-of-abelian-generators) while preserving coordinate-bound fingerprints. Cross-regime dualities and general symbolic reparameterizations remain outside the automated comparison.

The source JSON preserves the pinned inventory. The CSV and SQLite exports contain the normalized specifications. Paper references may carry locators and parameter-name mappings; theory aliases are navigation aids, not identity data.

Each assessed paper–theory reference records `assumed_parts`: exact gauge factors, whole matter rows, or individual representation/charge cells supplied by the atlas. An unflagged component of an assessed inventory comes from the source, including explicitly inherited content. There is no free-text assumption field or separate taxonomy of completion types.

Workers and manual intake use `coordinates: specification`, the submitted factor IDs and zero-based matter-row indices. The writer converts them to `coordinates: canonical-1`: factor and row positions in the exact canonical identity inventory. Each saved assessment is bound to the exact mathematical fingerprint; changing the inventory requires reassessing its flags. A saved matter flag has `{row, copies}`; a cell flag has `{row, factor, copies}`. These counts preserve the assumed portion when identical representation rows aggregate. Scalar realification, Weyl splitting, charge normalization, parameter renaming and factor permutations are traced by the same calculation used for mathematical identity. Genuine automorphisms are resolved by minimizing the provenance sidecar only among maps onto the same canonical inventory. This never changes a theory fingerprint.

When a change of Abelian basis mixes columns, an assumption about a single charge can become a statement about a linear combination of retained charges. For a nonempty assessment, `source-bases-1` records the source specification and its original `canonical-1` flags. Validation checks the source fingerprint and the exact equivalence to the retained theory. Each paper's flagged rows and charge cells are displayed in the basis in which they were assessed. Repeat assessments in the same coordinates use the ordinary merge rules. Partial assessments in different bases can coexist, and a source-complete assessment resolves them.

Three empty flag lists mean the paper supplies the full inventory. We apply the same convention to older links with no recorded assumptions. The theory flag `completion_assumed` is true only if every linked paper requires a completion. Distinct paper references retain their own flags when theories merge. When the same paper is reassessed, a direct source witness for a component removes its assumed status. Source-complete records do not inherit another paper's assumptions.

SQLite stores the nullable derived flag in `entries` and the nullable structured `assumed_parts_json` object in `entry_papers`. The website shows the flagged components under the corresponding reference. The SQL `matter` table stores row identifiers, Lorentz representations, scalar-counting conventions and multiplicities; `matter_representations` supplies the exact gauge components of those rows.

Run `make build` and `make check`. Checks cover strict ingestion, normalization, typed charge storage, exact duplicate reconciliation, both browsing paths, SQL/JSON agreement and frontend behavior. They do not certify physical consistency or the correctness of a paper's claims.
