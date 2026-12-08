# Reproducibility

This guide describes the GitHub edition `rev4-gh1` (`EDITION.md`): frozen revision 4 with the corrections of `audit/CORRECTION_ADDENDUM_rev4.md` applied and nine revision 4 files left out (`EDITION_EXCLUSIONS.csv`).

## Running the checks

Requirements: Python 3.13 with NumPy, SciPy and pandas, plus networkx, shapely and pyproj for the recovered-evidence step (`environment/requirements.txt`), on Linux or macOS. From the repository root:

```
python scripts/run_all.py
```

The last run took about 35 seconds. No network access is needed. Outputs go to `results/`. Each script can also be run on its own:

```
python scripts/verify_repository.py
python scripts/verify_campaigns.py            # or: verify_campaigns.py W2 Stress
python scripts/reproduce_w4.py
python scripts/verify_recovered_evidence.py
python scripts/reproduce_summaries.py
python tests/run_negative_controls.py         # each check must fail on damaged evidence
```

None of them starts a simulation, contacts the network or writes inside `archive/`. `verify_campaigns.py`, `reproduce_w4.py` and `verify_recovered_evidence.py` run the original tools on temporary copies of the archived folders, because the original tools import from their own directory and Python could otherwise write bytecode caches there. Where an original tool depends on its own folder being on the import path, the wrapper clears `PYTHONSAFEPATH` for that call only.

Pass rules (corrections C-03 to C-06):

- `run_all.py` hashes every file under `archive/` before the first step and after the last. Any added, removed or changed file, or any bytecode cache under `archive/`, fails the run. That no simulation is launched is recorded as a declaration (`simulations_launched_declared`), because a run cannot observe it.
- A check that cannot run in this edition is listed under `checks_not_run` in `results/verification/SUMMARY.json`, with the reason. It is never counted as passed.
- A sensitivity-only comparison that does not reproduce is listed under `exceptions_not_in_pass_decision`, with its differing values.

To check the repository files without running anything:

```
sha256sum -c SHA256SUMS.txt
```

## What is reproduced, and from what

Four levels of evidence exist. Each claim in `CLAIMS_TO_EVIDENCE.csv` names the level it rests on.

| Level | Meaning | Campaigns |
|---|---|---|
| R1 receipts | Every run receipt is present, hash-checked against the completion receipt, and the frozen analysis is recomputed from the receipts. | W1, W2, W3, Stress |
| R2 endpoint export | A per-job export (completed and unserved counts plus receipt hash) is present and reconciled against the frozen completion report; the analysis is recomputed from it. The receipt payloads behind it are not present. | W4 |
| R3 job export | Derived per-job exports (arrival cohorts, depot access, duration, shutdown) produced on the original VM. Checked here job by job against R1 receipts (UTP) or the R2 export (UM) on the fields they share. Fields they do not share are taken from the export as is. | R22D exports |
| R4 recorded only | A value recorded in a frozen file that no script here recomputes. | see `MISSING_MATERIALS.md` |

### R1: W1, W2, W3 and Stress

`scripts/verify_campaigns.py` runs `archive/C2_reproducibility_v1/tools/verify_campaign.py` unchanged. For each campaign it checks:

- the hash chain protocol → protocol checksum → completion receipt → final analysis, and that the analysis plan is identical in all three places;
- every file fingerprint listed in the protocol (101 in total);
- that the receipt archive holds exactly the expected receipts, each matching the completion receipt hash;
- job identity, trial-seed assignment, request accounting, and that matched jobs share one canonical workload hash;
- receipt-level backend source hashes;
- a full recomputation of the archived `analyze.compute` result from receipts, compared with `final_analysis_v1.json` at relative tolerance 1e-9 and absolute tolerance 1e-8.

The wrapper then compares each result, field by field, with the record made when the deposit was built (`archive/C2_reproducibility_v1/evidence/campaign_verification.jsonl`). A difference, a missing field or a missing record fails the step (correction C-03).

Last run: W1 9,264 receipts, W2 3,084, W3 3,084, Stress 3,852. Maximum difference 0.0 in all four. The output agrees field for field with the record made when the deposit was built (`archive/C2_reproducibility_v1/evidence/campaign_verification.jsonl`).

What this does not cover: the per-run raw result folders (their checksums are recorded in receipts but the folders were never supplied, so 501,384 raw checksum entries are not rehashed here), a fresh simulation replay, and the original VM environment.

All four receipt archives are the original containers. W1, W2 and W3 were restored from an earlier delivery and Stress from the 8 December 2026 recovery delivery; all four match the original C2 manifest exactly. (Until that recovery, the repository held a Stress container rebuilt from the original receipt files, SHA-256 b84cabe4…; it has been replaced and is no longer used.) `PROVENANCE.csv` names the source of each restored file.

## How the archive was assembled

`scripts/build/assemble_archive.py` built `archive/`, `PROVENANCE.csv` and `EXCLUDED_MATERIALS.csv` from the starter handover, the seven review packages, the restore sources listed above and the 8 December 2026 recovery deliveries. It refuses any restored file whose hash differs from the recorded value. It needs those input files, which are not in this repository, so it is kept for audit and is not part of `run_all.py`.

### R2: W4

`scripts/reproduce_w4.py` runs `archive/packages/R19_Cross_Network_Results_v1/reproduce.py` unchanged on a temporary copy. It checks the fingerprints of its inputs, that all 3,072 endpoint rows match the release job list and the completion report's receipt hashes, that confirmatory seeds do not overlap 640 historical seeds or the pilot and technical pools, that matched jobs share workloads, and that totals and the six intervals match the frozen analysis. It writes five tables; all five match the archived copies.

The endpoint values themselves cannot be re-derived here. The raw W4 receipts and run folders remained on the original VM. The VM audit record (`archive/W4_records/R20_VM_AUDIT_20261207T050823_4834.json`) states that on the VM all 3,072 confirmatory and 96 pilot W4 receipts matched their commit sets, with 0 raw payloads rehashed, and that the historical raw files were present (mode `regular_file_presence_only`). It was produced on the VM and cannot be rerun here.

### Recovered evidence (8 December 2026)

`scripts/verify_recovered_evidence.py` checks the files from both recovery deliveries against records that existed before the recovery, and reruns original tools that needed them. Results go to `results/verification/recovered_evidence.json`.

| Check | What it does | Last run |
|---|---|---|
| UM network inputs | Hashes the 8 files listed under `original_source` in the W4 `BASELINE.json`, plus every file hash in the archive's derived, graph and feature manifests | 15 of 15 match, including the depot registry referenced by every W4 profile |
| UM static access | Runs `access()` from the original `audit_regime.py` (R22 UM audit package) on the recovered UM graph and registry, with motion functions taken by AST from the archived W2 application (2bd9209e…). Directed shortest paths from 3 depot roles to 179 demand nodes; no simulator. | 537 rows, byte-identical to the archived R22D export `UM/static_depot_access.csv`; role summaries match the package's offline verification |
| Technical fixture archive | Container hash against four earlier records; ZIP integrity; member count; every per-file checksum and receipt hash listed in the R18.13b VM report | 768 members, 624 file checksums and 24 receipts match |
| Original pilot test | Runs `test_pilot.py --archives technical_archive_evidence.zip` (R18_20) unchanged. It validates the 24 fixtures with the frozen W2 validator and runs negative controls, including one that confirms the controller refuses to start without an approval file. No engine is invoked. | Passed: 24 fixtures, 15 negative controls, 0 simulations |
| R21 source audit | Runs the original `verify_sources.py` with the C2 files, the recovered UM archive and the R20 VM report. The script reads C2 files by name only. In this edition, which does not hold the C2 container, a temporary ZIP of `archive/C2_reproducibility_v1/` stands in for it. | Output identical to the frozen `source_audit.json` (in the frozen master, also with the original container) |
| R18.13b independent audit | Runs the original `preflight/audit_completed.py` with the VM report, the technical archive and the recovered R18.13b review ZIP | Output byte-identical to the frozen `R18_13b_independent_audit.json` (24 fixtures, 216 negative controls, 24 matches with R18.12) |
| C1 post-hoc export verifier | Runs the original `verify_exports.py` from the recovered C1 package on a temporary extraction | All 8 outputs byte-identical to the package's recorded self-test; 112 of 112 checks pass. Raw extraction is not rerun. |
| Development records | Checks the completion receipt's payload hash and the three files it names; compares two of them with C2 protected objects | All match; `receipt_set_sha256` not recomputed (definition undocumented) |
| C2 deposit container | SHA-256 against the value in R22D `reproduce.py`; ZIP integrity; two-way member comparison with `archive/C2_reproducibility_v1/` | **Not run in this edition** (container excluded as a duplicate). Passed in the frozen master: hash matches, 204 of 204 members identical. |
| R22D comparative reproduction | Runs the original R22D `reproduce.py` with the C2 container on a temporary copy of the package | **Not run in this edition** (needs the container by hash). Passed in the frozen master: 4 of 4 outputs byte-identical. |

Limits: the UM extraction script's identity, and the R18.13b review container's, rest on their own manifests and member-by-member matches, because no earlier record names either container by hash. Its per-job part (`run()`) needs the raw W4 folders on the VM and is not run. The technical fixtures are validation-only runs and are not research observations.

### R2 output set

`reproduce_w4.py` requires six named outputs from the R19 script: five CSVs, compared numerically at absolute tolerance 1e-10, and `verification.json`, compared byte for byte. A missing reference, an output that is not regenerated, or an unexpected extra file fails the step (correction C-04).

### Summary tables

`scripts/reproduce_summaries.py` recomputes each summary from the lowest level available and compares it with the last frozen table set (`archive/packages/R25B_Final_Followup_v1/tables/`) and, where relevant, with the frozen analyses.

| Output in `results/tables/` | Recomputed from | Compared with | Result |
|---|---|---|---|
| `seed_contrasts.csv` | W2 receipts; W4 endpoints | R19 `seed_contrasts.csv` | reproduced |
| `main_contrasts.csv` | seed contrasts | Table03; W2 and W4 frozen analyses | reproduced |
| `cell_means.csv` | W2 receipts; W4 endpoints | TableS01 | reproduced |
| `strata.csv` | W2 receipts; W4 endpoints | TableS06 | reproduced |
| `arrival_cohorts.csv` | R22D job exports (R3) | TableS02 | reproduced |
| `operating_metrics.csv` | R22D job exports (R3) | Table05 | reproduced |
| `depot_coverage.csv` | R22D job and static exports (R3) | TableS03 | reproduced, except `weight_pct` (copied); the UM static columns are also re-derived from original inputs (`um_static_access_rederived.csv`) |
| `robustness_exploratory.csv` | archived R19 seed contrasts, original M8 script | TableS05 | reproduced |
| `robustness_exploratory_from_receipts.csv` | receipt-derived seed contrasts, same script | TableS05 | all columns reproduced except three UTP Wilcoxon p-values (see below) |
| `shutdown.csv` | W2 receipts; R22D UM export (R3) | TableS04 | reproduced |
| `supporting_campaigns.csv` | frozen W1, W3, Stress analyses (verified at R1) | Table04 | reproduced |

Wilcoxon tie sensitivity. The seed contrasts recomputed from receipts agree with the archived ones to about 1e-14. The Wilcoxon signed-rank test ranks absolute values and counts exact equality as a tie, so differences at that level split ties (for the UTP equal-fleet contrast, 45 distinct absolute values instead of 22 after rounding to 1e-9). The three UTP Wilcoxon p-values then move by up to about 28% in relative terms: for example 3.89e-11 against the frozen 4.88e-11. All stay below 1e-10, and the frozen table is reproduced exactly from the archived contrasts. The same result appears under SciPy 1.17.0 and 1.18.1. P-value columns are compared on relative difference so that an absolute tolerance cannot hide this.

`results/verification/summary_reproduction.json` states the counts: 13 comparisons in the pass decision, all reproduced, and 1 sensitivity comparison reported separately, with its three differing values listed under `exceptions` (correction C-06).

Two further checks: the R22D UTP job export agrees with the W2 receipts on completed, unserved, run id and duration for all 3,072 jobs; the R22D UM export agrees with the W4 endpoints on completed and unserved for all 3,072 jobs.

Not recomputed: Table01 (model settings, listed in `docs/simulation_model.md`), Table02 (campaign counts, covered by the R1 and R2 checks), and the hotspot weight share column of TableS03.

## Statistical definitions

The scripts use the frozen definitions and do not change them. See `docs/statistical_methods.md`. In short: per seed block, the unserved count per 100 requests is averaged over the 6 scenario-by-dispatcher runs of each cell; contrasts are differences of these cell means; intervals are two-sided paired t over 128 blocks (64 in W1), Bonferroni-adjusted within each frozen family and not across families.

The robustness table (bootstrap, sign-flip, Wilcoxon) is exploratory. It was added after the frozen analyses and does not replace them.

## Original package scripts that cannot run here

| Script | Why |
|---|---|
| `archive/packages/R22_UM_Regime_Audit_v1/audit_regime.py` (`run()`) and `audit_raw_endpoints.py` | Read the raw W4 run folders on the VM. Only the static part (`access()`) runs here. |
| C1 original post-hoc scripts (`original_scripts/` in the C1 package) | Read raw W2 run folders on the VM. The port-queue extractor among them was never located. |
| `archive/packages/R22C_Methodology_Corrections_v1_FIX2/export_utp.py` | Reads raw W2 run folders on the VM, which were never supplied. |
| `archive/packages/R22D_Comparative_Evidence_v1/reproduce.py` | Needs the original C2 deposit ZIP by hash; that duplicate container is not in this edition. Runs in the frozen master. |
| `verify_tables.py` (R25B) | Reads the manuscript source. Left out of this edition (`EDITION_EXCLUSIONS.csv`). |
| `archive/C2_reproducibility_v1/tools/check_vm_dependencies.py` | Written to run on the original Ubuntu VM against original absolute paths. |
| `archive/packages/R18_21_W4_Results_Audit_v1/audit_raw_endpoints.py`, W4 controller and worker scripts | Need the VM, its raw W4 folders, or simulator execution. Not authorised. |
| `archive/R23_Publication_Assets_v1/build.py` | Not run. It rebuilds figures, which is outside the scope of this verification. |
| Campaign `runner.py`, `prepare_*.py` and W4 controller and worker scripts | Start or prepare simulations. Not authorised. |
| Campaign `test_w1.py`, `test_w2.py`, `test_w3.py` | Pre-run tests of the campaign preparation code. Not run here. |
| W4 `check_preflight.py`, `audit_pilot.py` | Need a fresh VM workspace or the live pilot run folders. |
| W4 `test_contract.py`, `test_confirm.py` | Offline contract tests that do not depend on the recovered material. Not part of this verification; not run. |
