# Reproducing the manuscript census and figures

The 15 December 2026 Atlas release includes the completed Sol review. The manuscript census and all three figures use its 11,688 theories, 31,307 linked papers and 62,595 distinct paper–theory associations. The saved release descriptor pins the catalogue and the saved website manifest identifies the exact public map, author index and topic data.

- [Source release and checksums](data/catalogue_snapshot.json)
- [Website manifest](data/website_manifest.json)
- [Census and catalogue checksum](census.json)
- [Basis changes used in the earlier 7 December census](data/abelian_basis_audit.json)

The paper counts a link with no recorded assumptions as requiring none. In the local catalogue, 2,008 such links now carry explicit empty lists and 198 theories gained a false completion flag. The release and the corrected copy have the same theories, papers and links. The census check accepts the two exact catalogue checksums recorded in the snapshot descriptor. Table 4 ranks theories by distinct linked papers, as in Figure 2c.

## Replot from the saved data

From the repository root, run the following commands. Matplotlib produces Figure 2 and the problem and mechanism histograms in Figure 3. The plotting script also writes the Section 4 counts to the `landscape` field in [catalogue_statistics.json](data/catalogue_statistics.json). For Section 4.3 it uses the pinned [metadata](../../atlas/topic-metadata.json.gz) and [keyword dictionary](data/topic-keywords.json) to distinguish topics mentioned together in one paper from topics spread across several papers. Figure 1 uses the archived website renderer. Node.js computes the annotation positions from the two map layouts, and pdfLaTeX typesets the labels with TikZ and the standalone class. The command below uses WeasyPrint for the base map, with Chrome or Chromium also available via the `--engine chrome` option.

```sh
python3 paper/analysis/analyze_catalogue.py --check
python3 paper/analysis/plot_catalogue_statistics.py
python3 paper/analysis/plot_atlas_map.py --engine weasyprint
mkdir -p output/icml2027
(cd paper/icml2027 && latexmk -pdf -outdir=../../output/icml2027 main.tex)
cp output/icml2027/main.bbl paper/icml2027/main.bbl
cp output/icml2027/main.pdf paper/bsm-atlas.pdf
```

The statistics script also regenerates `data/catalogue_models_per_paper.csv`
and `data/catalogue_connections_per_model.csv` from the frozen inputs. These
two local exports are excluded from version control.

The [manuscript folder](../icml2027/) contains the LaTeX and BibTeX sources, the compiled bibliography, the census macros and the three PDF figures. The plotting scripts put PNG previews in [figures](figures/). Build intermediates stay in `output/icml2027/`.

## Rebuild the statistics from the release

Use a checkout with the pinned release files under `atlas/`, the published manifest and its catalogue, map and topic data under `website/`, and the matching website renderer. The histogram inputs record the published asset checksums. Set `RELEASE_CHECKOUT` to that checkout.

```sh
python3 paper/analysis/prepare_catalogue_snapshot.py \
  --checkout "$RELEASE_CHECKOUT" --date 2026-12-15 \
  --manifest data/manifest-6f2c47a490f896a129aadfce5de86c81c13dbc59e88515276c673796d31b3ecc.json
```

The published release already consolidates equivalent Abelian bases. Run the plotting and manuscript commands above after refreshing the inputs.
