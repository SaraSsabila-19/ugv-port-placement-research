# R23 — Publication assets v1

Private IEEE T-ITS manuscript review assets; not a final submission or public deposit. No new simulations, rerouting, raw-archive extraction, or original-protocol changes were performed.

## Start here
- `FIGURE_ATLAS.pdf`: seven figures in proposed main/supplement order. PDF pages have native figure sizes, not manuscript page sizes.
- `figures/`: each figure as vector PDF and SVG plus 600 dpi PNG. Five main and two supplementary figures. The two-column figures are 7.16 in wide, single-column figures 3.54 in; final journal layout can be adjusted later.
- `FIGURE_CAPTIONS.md`: caption drafts and analysis scope.
- `MANUSCRIPT_TABLES.md`: condensed main tables for manuscript insertion.
- `TABLES.md`, `tables/`: eleven tables with readable Markdown plus full-precision CSV. Main tables 1–5, supplementary S1–S6. Numbering is provisional.
- `SOURCE_REGISTER.json`: exact upstream archive members and SHA-256 hashes for the 29 source files. The collection checked 469 manifest entries across eight prior packages; the UM graph additionally matches the baseline's frozen graph hash.
- `verification.json`: build checks. All six W2/W4 intervals reproduced from 256 seed rows; eight cell means/counts reconciled; signs of all twelve descriptive strata checked. No claims of fresh raw archive validation.
- `build.py`: local figure/table reproduction; reads only packaged copies and writes new derived assets here. No simulator dependency. Run `python build.py` with the listed Python dependencies. SVG/PDF rendering may differ slightly across library/font versions; source numbers are invariant.

## Critical reporting correction
The W3 estimate -0.0104167 (95% CI [-0.0302949, 0.0094616]) is the **port-allocation × charging-priority interaction**, not the direct FIFO-versus-lowest-SOC difference. The direct low-SOC-minus-FIFO policy contrasts under the two port allocations are reported separately in Table 4; verify sign convention against the archived W3 plan when drafting. None is an equivalence test. This supersedes ambiguous wording in earlier handovers. The stress A_balanced-A result is a secondary contrast, not the stress primary B-A. No new hypothesis or changed inference.

## Release gates
The geographic assets are private drafts; retain the OSM attribution, confirm UTP source lineage and all release rights before public distribution. UM ODbL source notice was documented in R21. Full-text novelty checks L05/L11 and other pending literature checks remain open. Code ownership, data-access arrangements and final manuscript integration remain open. These figures and tables are sufficient for R24 drafting, not evidence of submission readiness. The included source graphs are private review inputs, not a public data release.
