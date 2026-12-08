# UGV port placement research: fleet placement and charging-port allocation

Simulation evidence, reproducibility scripts and technical documentation for a study of small autonomous electric ground vehicle (UGV) fleets serving campus ride requests. The study asks whether spreading six charging ports evenly over three depots (2/2/2), rather than concentrating them (1/2/3), changes how many requests go unserved, and whether the answer depends on where the twelve vehicles are based.

> **Private research repository. No licence is granted.** All rights are reserved by their holders until they decide otherwise (`LICENSE_STATUS.md`). Do not redistribute or make this repository public without the owner's approval.

This is the GitHub edition of the frozen private master, revision 4, with the independently audited correction addendum applied (`EDITION.md`). The scientific evidence under `archive/` is byte-identical to revision 4. Manuscripts, manuscript sources, supplementary manuscript documents, drafts and manuscript review reports are not included.

## Contents

- [Main results](#main-results)
- [Quick start](#quick-start)
- [What the verification covers](#what-the-verification-covers)
- [Repository layout](#repository-layout)
- [The study in brief](#the-study-in-brief)
- [Evidence, provenance and limits](#evidence-provenance-and-limits)
- [Rights and access](#rights-and-access)

## Main results

Unserved requests per 100, paired over 128 matched seed blocks; each block is averaged over three demand scenarios and two dispatch rules. Each contrast is the change from concentrated (1/2/3) to even (2/2/2) ports.

| Network | Even fleet 4/4/4 | Uneven fleet 2/4/6 | Interaction |
|---|---|---|---|
| UTP campus (W2) | −0.765 (98.75% CI −0.921, −0.609) | +0.476 (0.320, 0.631) | +1.240 (95% CI 1.091, 1.390) |
| UM campus (W4) | −0.582 (97.5% CI −0.727, −0.436) | +0.443 (0.318, 0.568) | +1.024 (95% CI 0.875, 1.174) |

With an even fleet, even ports reduce unserved requests. With an uneven fleet matched to the concentrated ports, even ports increase them. The sign reverses on both networks. The effects are small next to the overall loss: 17.27% of requests went unserved on UTP and 49.62% on UM, which runs close to saturation.

Results that do not favour the study are kept. Even ports increased fleet shutdown time on UTP at both fleet placements. Changing charger admission from first-come to lowest-charge-first produced no statistically detectable charging-priority × port-allocation interaction under the tested conditions (W3); the interval includes zero and does not establish equivalence. At 100 requests with the baseline energy model, port balancing had no statistically detectable effect (W1); that interval also includes zero. Every finding, with its evidence file and how it was checked, is in `CLAIMS_TO_EVIDENCE.md`.

UTP values are recomputed from the 3,072 original run receipts. UM values are recomputed from the frozen W4 endpoint export, because the raw W4 receipts stayed on the original virtual machine.

## Quick start

Requirements: Python 3.13 on Linux or macOS, with the packages in `environment/requirements.txt` (NumPy, SciPy, pandas, networkx, shapely, pyproj). No network access is needed after installation, and nothing here runs the simulator.

```bash
git clone https://github.com/SaraSsabila-19/ugv-port-placement-research.git
cd ugv-port-placement-research
python -m pip install -r environment/requirements.txt

sha256sum -c SHA256SUMS.txt              # every file against the manifest
python scripts/run_all.py                # five verification steps, about 35 s
python tests/run_negative_controls.py    # checks that each step fails on damaged evidence
```

`run_all.py` writes its reports to `results/verification/` and prints `ALL PASSED` only if every available step passes and the archive is byte-for-byte unchanged afterwards. Checks that cannot run in this edition are listed by name and never counted as passed.

## What the verification covers

| Step | What it checks |
|---|---|
| `scripts/verify_repository.py` | Every archived file against `PROVENANCE.csv`; the 23 original checksum manifests inside the archive (1,548 entries); exclusions from `EXCLUDED_MATERIALS.csv` and `EDITION_EXCLUSIONS.csv`, matched by hash; identity of the network inputs |
| `scripts/verify_campaigns.py` | The original C2 verifier for W1, W2, W3 and Stress: hash chains, 19,284 receipts, seeds, pairing, full recomputation of each frozen analysis; agreement with the archived verification record |
| `scripts/reproduce_w4.py` | The original R19 script on the W4 endpoint export: 3,072 receipt hashes, seed isolation, the six intervals; six named outputs must match |
| `scripts/verify_recovered_evidence.py` | UM network inputs, UM static access re-derived, W4 technical fixtures, development records, and reruns of original audit tools (pilot test, R21 source audit, R18.13b audit, C1 export verifier) |
| `scripts/reproduce_summaries.py` | Thirteen summary comparisons recomputed from receipts, endpoints and job exports against the last frozen tables; one sensitivity comparison reported separately |
| `scripts/run_all.py` | Runs the five steps and hashes all archive files before and after |

Results of the last run are in `VERIFICATION_REPORT.md`. How each check works, and what it does not establish, is in `REPRODUCIBILITY.md`.

## Repository layout

```
README.md                    this file
EDITION.md                   how this edition relates to the frozen master revision 4
VERIFICATION_REPORT.md       results of the last verification run
UPLOAD_VERIFICATION.md       check of the uploaded repository on a fresh clone from GitHub
REPRODUCIBILITY.md           how each check works, evidence levels, scripts that cannot run here
CLAIMS_TO_EVIDENCE.md/.csv   claim-to-evidence register
MISSING_MATERIALS.md         what is absent or cannot be verified
LICENSE_STATUS.md            rights status (no licence granted)
PROVENANCE.csv               every archived file of revision 4: path, SHA-256, size, status, origin
EXCLUDED_MATERIALS.csv       manuscript material left out of revision 4, with hashes
EDITION_EXCLUSIONS.csv       revision 4 files left out of this edition, with hashes and reasons
SHA256SUMS.txt               checksums of every file in this edition
docs/                        study overview, simulation model, statistical methods, campaigns, data dictionary
scripts/                     verification and reproduction scripts (read-only)
  build/                     the tool that assembled archive/ (needs the original deliveries)
tests/                       negative-control tests for the verification scripts
results/                     outputs of scripts/ (tables and verification reports)
environment/                 package requirements
audit/                       independent audit of revision 4, correction addendum, defect register, audit tools
archive/                     frozen evidence, byte-identical to revision 4
  C2_reproducibility_v1/     W1, W2, W3, Stress: protocols, simulator code, network inputs, receipts, analyses
  R18_20_W4_.../             W4 production code, protocol drafts, preflight, technical fixtures
  W4_records/                W4 approvals, release, analysis record, VM audit reports
  R23_Publication_Assets_v1/ figure build code, figure source data, figures, tables, network graphs
  packages/                  later analysis and audit packages (R18_21 to R25B, R22 UM audit), extracted
  handover/                  handover and recovery records
```

## The study in brief

| Item | Setting |
|---|---|
| Fleet | 12 vehicles, 3 depots, 6 charging ports |
| Factorial cells | fleet placement (4/4/4 or 2/4/6) × port allocation (1/2/3 or 2/2/2) |
| Demand | 150 requests released over 30 minutes; 480 s pickup deadline; 25% starting charge |
| Dispatch | greedy and Hungarian assignment on the same workloads |
| Networks | UTP campus (W1, W2, W3, Stress) and UM campus (W4) |
| Inference unit | one matched seed block; paired t intervals, Bonferroni within each frozen family |
| Protocols | frozen by SHA-256 before each campaign; not registered with an outside registry |

| Campaign | Purpose | Inferential runs |
|---|---|---|
| W1 | port balancing under four energy models and two demand levels | 9,216 |
| W2 | fleet placement × port allocation on UTP | 3,072 |
| W3 | charger admission rule × port allocation | 3,072 |
| Stress | prospective replication of an earlier site and port contrast | 3,840 |
| W4 | fleet placement × port allocation on UM | 3,072 (96 pilot runs excluded) |

Details: `docs/study_overview.md`, `docs/simulation_model.md`, `docs/statistical_methods.md`, `docs/campaigns.md`, `docs/data_dictionary.md`.

## Evidence, provenance and limits

- Every archived file is listed in `PROVENANCE.csv` with its SHA-256 and origin. Eighteen were restored from later deliveries, each only after matching a hash recorded before it was restored.
- Nine revision 4 files are left out of this edition, each listed with its hash in `EDITION_EXCLUSIONS.csv`. One is the 82 MB C2 deposit ZIP, a duplicate whose 204 members are all present, byte-identical, under `archive/C2_reproducibility_v1/`; the two checks that need the container itself are reported as not run here, and they pass in the frozen master. The other eight are manuscript development material: literature registers, claim-wording gates, a search log, a manuscript build check and a tool that only reads the manuscript.
- Evidence levels: W1, W2, W3 and Stress are recomputed from receipts; W4 from the endpoint export; some job-level fields (arrival cohorts, per-job depot access, UM shutdown and duration) rest on exports made on the original VM.
- Still unverifiable from the files: raw run folders (501,384 recorded raw-file checksums) and raw W4 receipts, which stayed on the VM; the original W2 port-queue extractor; runtime parity with the VM; UTP input lineage; field calibration. See `MISSING_MATERIALS.md`.
- Original files record absolute paths on the machine that produced them. They are left unchanged, because editing them would break the recorded hashes.
- The OpenStreetMap-derived UM feature data contain public contact tags of university departments. No credentials or private keys are present; the scan is described in `VERIFICATION_REPORT.md`.

## Rights and access

- Private repository. No `LICENSE` file, no licence grant, no DOI, no public deposit.
- Code ownership and release permission, UTP data lineage and rights, and ODbL obligations for the OpenStreetMap-derived UM data are open questions (`LICENSE_STATUS.md`).
- Map data © OpenStreetMap contributors, available under the Open Database License (ODbL) 1.0: https://www.openstreetmap.org/copyright
