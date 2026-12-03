# Calculated theory properties

The build calculates properties from every stored specification, without
changing identity or imposing a consistency intake gate. Every exported theory
has `properties.fingerprint`, matching its identity; anomaly results also retain
the SHA-256 of the exact specification. Results are regenerated on each build.

Open a theory's **Properties** button, or use
`#theory/ENTRY_ID?panel=properties`. Full JSON, CSV `properties_json` and SQLite
`entry_properties` retain the results. Assess a frozen source without building:

```sh
python3 -B -m bsm_atlas.properties --catalogue atlas/catalogue.json \
  --output output/entry-properties.json
```

The report includes the source-file hash, theory count and status summary.

## Perturbative anomalies

`weyl-anomalies-1` sums exact 4D left-handed spin-1/2 contributions, including
flavor multiplicities and spectator dimensions. It checks every non-Abelian
cubic coefficient, every non-Abelian-squared–U(1) coefficient, every unordered
U(1) triple including repetitions, and each gravitational–U(1) coefficient.
Dimensions use the Weyl formula. Quadratic indices use
`2T(R) = dim(R) (lambda,lambda+2rho) / dim(g)`, with long roots squared 2.
SU(N) cubic indices use the shifted-weight cubic Casimir, normalized to +1 on
the first fundamental. Other simple algebras have no cubic adjoint invariant;
E6's cubic tensor on the 27 is not a local gauge anomaly.

Statuses are `cancels`, `nonzero`, `conditions_not_resolved`, `unsupported`, or
`resource_limit` for bounded symbolic expansions (global tests still run).
For symbolic families, identically vanishing polynomials establish cancellation
throughout the domain. Otherwise, the displayed equations must vanish together
within the stored domain; constraints and domain nonemptiness are not solved.
An unavoidable nonzero constant gives `nonzero` even in a symbolic family.

Scalars and ordinary vectors do not contribute to these chiral fermion checks.
Higher-spin/tensor formulations and non-4D spectra are unsupported. Extra
Green–Schwarz, Wess–Zumino, inflow or other cancellation sectors are not inferred.
A nonzero coefficient concerns the recorded spectrum, not every completion of
the cited paper. All arithmetic is integer or rational.
Reference: [Bilal](https://arxiv.org/abs/0802.0634).

## Global anomalies

The separate global result always has `complete: false`. Implemented tests are
the ordinary Witten mod-2 sums for SU(2) and Sp factors on the simply connected
semisimple cover on spin manifolds. They use arbitrary representations through
2T(R) with spectator dimensions, rather than just counting doublets.
`cover_tests_pass` means these tests pass or no relevant factor occurs;
`witten_anomaly` means an odd index sum under these assumptions.

The stored Lie algebra does not specify the global gauge group, centre quotient
or allowed bundles. Arbitrary global forms, generalized spin structures, the
new non-spin SU(2) anomaly and a complete global-anomaly classification are not
certified. References: [Wang–Wen–Witten](https://arxiv.org/abs/1810.00844),
[Davighi–Lohitsiri](https://arxiv.org/abs/2001.07731).

## Renormalizable operators

`renormalizable-characters-1` counts **real coefficient components** in the most
general nongravitating 4D scalar/Weyl component theory with canonical kinetic
terms for Poincaré entries. The count allows all gauge-invariant interactions
without paper-specific Z2, CP, flavor constraints or special coupling values.
Super-Poincaré entries use the supersymmetric calculation below.

The interface labels this count **Renormalizable operators**: it is the dimension
of the real space of independent Hermitian operators with freely variable
coefficients, before field-basis redefinitions. A complex operator O and its
conjugate supply two Hermitian combinations, O + O† and i(O − O†), when its
coefficient is unconstrained complex. Flavor components and independent gauge
contractions are counted separately. Canonically fixed matter kinetic terms
are not counted. The stored `parameters.total` field retains its name for export
and URL compatibility; the calculation is unchanged.

For S, the complexification of the full real scalar module, and F, all
left-handed Weyl representations including flavors, the matter count is:

* Real potential coefficients: singlets in Sym^k(S), for k=1,2,3,4.
* Complex mass coefficients: singlets in Sym^2(F).
* Complex Yukawa coefficients: singlets in S tensor Sym^2(F).

Complex counts contribute twice to the real total. The symmetric fermion
product accounts for the antisymmetric spin contraction; pseudoreal gauge
irreps consequently have antisymmetric flavor masses. A real-type scalar
module contributes R to S; complex and pseudoreal modules contribute R plus
its conjugate. These rules respect `real_module` counting.

The total includes one gauge kinetic coefficient per simple factor, n(n+1)/2
for n U(1) factors (including kinetic mixing in the fixed generator basis),
and one theta angle per simple factor. Vacuum energy, gravity and Abelian theta
terms are excluded under the usual flat-space convention without monopole or
extra global-structure input. Scalar tadpoles are included.

Freudenthal recursion constructs exact irrep characters and checks their Weyl
dimensions. Newton identities give symmetric powers; the finite Weyl
denominator sum projects onto singlets with exact U(1) charge matching. This
counts coefficients without constructing explicit invariant tensors or printing
the full Lagrangian. Interaction enumeration is also deterministic; see
[Sym2Int](https://renatofonseca.net/sym2int/).

Resource limits on dimensions, weights, Weyl groups, character storage and
multiplication operations give `resource_limit` with a null count, never a
partial number. Symbolic charge families need separate counts on charge loci;
they are `not_computed`. Non-4D, vector and higher-spin matter are unsupported.

### E6 component certificate

The portable [operator certificate](parameter_certificates.json) pins the full
spectrum and gives 18 interaction types with 315 real matter coefficients.
The potential counts by scalar degree are 0, 12, 38 and 183. Fermion masses
and Yukawa interactions give 3 and 38 complex coefficients respectively.
Including the gauge coupling and theta angle gives 317 operators.

## Supersymmetric theories

The build and the standalone report use the same spacetime assignment.
For super-Poincaré entries the anomaly checker sums the oriented Weyl fields
of the multiplets, including the adjoint gauginos. The source component
inventory remains the reference for the anomaly specification hash.

The SUSY counts use the entry’s exact rigid supersymmetry and gauge algebra.

For N=1, the real count is twice the number of gauge singlets in degrees
one through three of the symmetric algebra of the chiral multiplets. This
gives the holomorphic superpotential coefficients. Add gauge kinetics, one
theta angle per simple factor and one Fayet–Iliopoulos coefficient per Abelian
factor. Gauge and superpotential couplings set the associated component
interactions. Matter kinetic terms are fixed by canonical normalization.

As checks, one neutral chiral multiplet gives six real coefficients. The MSSM
spectrum gives four bilinears and 72 cubics in the general superpotential,
for 152 real coefficients. Adding three gauge couplings, two theta angles
and one Fayet–Iliopoulos coefficient gives 158 operators in total.

For N=4 super Yang–Mills with simple gauge factors the count is one gauge
coupling and one theta angle per factor. Other extended SUSY interaction
counts and unresolved spacetime assignments are left pending. Perturbative
anomaly checks are independent of that interaction-counting coverage.

Reference: [Martin, SUSY Primer](https://arxiv.org/abs/hep-ph/9709356).
