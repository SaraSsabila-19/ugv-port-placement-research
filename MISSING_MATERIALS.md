# Missing materials and open limits

GitHub edition `rev4-gh1`. This register is the revision 4 register with an added section on what this edition leaves out ("Left out of the GitHub edition", next) and one corrected reference. Everything else is unchanged.

## Left out of the GitHub edition

Nine revision 4 files are not in this repository. Each is listed with its SHA-256, size and reason in `EDITION_EXCLUSIONS.csv`, and all nine are in the frozen private master.

- `archive/containers/C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip` (82 MB). A duplicate: its 204 members are all present, byte-identical, under `archive/C2_reproducibility_v1/`. Without it, the C2 container check and the R22D `reproduce.py` rerun are reported as not run.
- Eight manuscript development files from the R22B and R25B packages: literature registers, claim-wording gates, a search log, a manuscript build check and `verify_tables.py`, which reads only the manuscript source.

Items here were not available to this repository, or could not be checked with what was available. None of them is reported as passed anywhere in `results/`.

Last update: 9 December 2026, after three recovery deliveries on 8 December 2026 (see "Recovered on 8 December 2026").

## Files that original manifests list but that are absent

`scripts/verify_repository.py` checks 1,548 entries in 23 original manifests. After the recoveries, the only absent entries are the 40 that were excluded on purpose. No file listed by an original manifest is missing for any other reason.

### Excluded on purpose (40 manifest entries)

Manuscript sources and PDFs, drafts of methods, results and related-work text, figure captions written as manuscript text, and review correspondence. Each removed file is listed with its SHA-256 and size in `EXCLUDED_MATERIALS.csv` (36 files), so its identity can still be checked against the original packages. One of them, `REVIEW_DECISIONS.md` from the R22 UM audit package, is a set of working decisions written in response to an independent review of the manuscript.

### Documented exception (1 manifest entry)

- R18_20 `SHA256SUMS_R18_18.txt`, `README.md`: this manifest records an older README that the R18.20 update replaced inside the original deposit. The present README matches the two later manifests in the same folder. The inconsistency is in the original material and is left as it is.

## Recovered on 8 December 2026

Every recovered file was accepted only after its hash matched a record that already existed in the archive, or, where no such record existed, after every member matched an archived copy.

### First delivery

`UGV_Repository_Missing_Evidence.zip` (SHA-256 6874737d…) and `Stress_original_receipts.zip` (56dccd88…).

| Recovered | Placed at | Hash record it matches | Further checks (results/verification/recovered_evidence.json unless noted) |
|---|---|---|---|
| Stress `receipts.zip` | `archive/C2_reproducibility_v1/campaigns/Stress/`, replacing the rebuilt container | C2 manifest; `OMITTED_MEMBERS.csv` | Original C2 verifier passes on all 3,852 receipts (`campaign_verification.json`) |
| `UGV_W4_Network_Inputs_v1.zip` | `archive/C2_reproducibility_v1/supporting/` | C2 manifest; `OMITTED_MEMBERS.csv` | 15 of 15 inner hashes match `BASELINE.json` and the archive's own manifests, including the UM depot registry; UM static access re-derived byte-identical; R21 source audit reruns identically |
| `technical_archive_evidence.zip` | `archive/R18_20_W4_Confirmatory_Candidate_v1/` | R18_20 manifests; R18.13b audit and VM report; `OMITTED_MEMBERS.csv` | 768 members, 624 file checksums, 24 receipts; original `test_pilot.py` passes |
| R18.13b VM report | `archive/W4_records/` | `report_sha256` in R18_20 `preflight/R18_13b_independent_audit.json` | Used for the checks above |
| `R22_UM_Regime_Audit_v1_REVIEW.zip` (UM export script `audit_regime.py`) | extracted to `archive/packages/R22_UM_Regime_Audit_v1/` | Own manifest and the bundle manifest only; no earlier record names it | Inputs match archived W4 records; its offline output is byte-identical to the R22D UM static export; its `access()` reproduces that table byte for byte |

### Second delivery

| Recovered | Placed at | Hash record it matches | Further checks |
|---|---|---|---|
| `C1_W2_Posthoc_Reproducibility_v1_REVIEW.zip` | `archive/C2_reproducibility_v1/supporting/` | C2 manifest; `OMITTED_MEMBERS.csv` | Own manifest passes; its W2 receipts are identical to the archived ones; its original `verify_exports.py` reruns with all 8 outputs byte-identical to the recorded self-test (112 of 112 checks pass) |
| `UGV_Development_Records_20261120.zip` | same folder | C2 manifest; `OMITTED_MEMBERS.csv` | Completion-receipt payload hash correct; protocol, execution plan and selection freeze match the hashes it names; protocol and execution plan are byte-identical to C2 protected objects |
| `UGV_Archive_Mechanism_Results_v1.zip` | same folder | C2 manifest; `OMITTED_MEMBERS.csv` | Container hash only; no internal hash record exists |
| 7 R23 PNG figures | `archive/R23_Publication_Assets_v1/figures/` | R23 manifest; `OMITTED_MEMBERS.csv` | None needed |
| `R18_13b_Completed_Technical_Archives_v1_REVIEW.zip` | `archive/W4_records/` | No earlier container hash. All 68 files are byte-identical to `archive/R18_20_.../technical/`, and its `live_R18_13a.json` matches the staging-report hash in the VM report. | The original `preflight/audit_completed.py` now runs in full; its output is byte-identical to the frozen `R18_13b_independent_audit.json` |

### Third delivery

| Recovered | Placed at | Hash record it matches | Further checks |
|---|---|---|---|
| `C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip` (82,353,767 B) | `archive/containers/` | SHA-256 dca689ca… hard-coded in `archive/packages/R22D_Comparative_Evidence_v1/reproduce.py` | All 204 members byte-identical to `archive/C2_reproducibility_v1/`, with no file present on one side only. The original R22D `reproduce.py` now runs and regenerates its four outputs byte-identical to the archived results. The R21 source audit now runs on this container instead of a stand-in, with output identical to the frozen record. |

The container duplicates the extracted C2 folder byte for byte. It is kept because two original scripts check or read the container itself; dropping it would lose nothing else.

What the recoveries do not settle:

- The UM export script's identity rests on its own package manifest, because no earlier record names it by hash. Its outputs agree with the archived export wherever they can be compared. Its per-job part (`run()`) reads the raw W4 folders on the VM.
- The R18.13b review container likewise has no earlier hash record; its content is established member by member.
- The technical archive holds 24 validation-only fixtures (one request each). They are excluded from inference and are not research observations.
- The development records' `receipt_set_sha256` is not recomputed, because its definition is not documented in the archive.

## Evidence that never left the original VM

- Raw per-run result folders for W1, W2, W3 and Stress. Receipts record 501,384 raw-file checksums; none is rehashed here. The R20 VM audit checked presence only.
- Raw W4 receipt payloads and run folders for 3,072 confirmatory and 96 pilot jobs. Only the endpoint export is here. The R20 VM audit reports that receipts matched commit sets on the VM, with 0 raw payloads rehashed.
- 780 protected historical files listed by path and hash in `archive/C2_reproducibility_v1/evidence/VM_missing_protected_files.csv`. They can only be checked on the VM with `tools/check_vm_dependencies.py`.

## Code and packages still missing, or that cannot run here

- The original W2 port-queue extraction script. The recovered C1 package confirms it was not located; C1's `verify_exports.py` independently reconstructs the queue aggregation from exported tables, which its README is careful to say is not recovery of the extractor.
- Scripts that read raw run folders on the VM: the R22D UTP export script (`export_utp.py`, 12,288 raw payload hashes verified on the VM), the per-job part of the UM export script (110,592 raw payload hashes verified on the VM), the C1 original post-hoc scripts, and the R18_21 raw endpoint audit. As a result, the job-level fields that have no receipt or endpoint counterpart (arrival cohort counts, depot access counts per job, UM shutdown share, UM episode duration) still rest on the exports alone.

## Things that cannot be established from the evidence

- Runtime parity with the original VM. Package versions are recorded, but no run here repeats the simulator.
- UTP input lineage. The UTP graph carries OSMnx metadata pointing to OpenStreetMap, but the original query, boundary, manual edits and the origin and weighting of the 87-row hotspot file were not recovered (R21 provenance review). The weights are modelling inputs, not observed demand.
- UM query text. The recovered archive holds the boundary response, the two cached Overpass responses and manifests with the requested snapshot date and retrieval times. The exact query text is still not verified, as the R21 audit records (`exact_original_query_verified: false`).
- Field calibration. Energy parameters are assumptions or analogues from published sources (see `docs/simulation_model.md`), not measurements of a real UGV. Demand scenarios are proxies.
- External preregistration. Protocols were frozen by hash inside the project before each campaign. No outside registry entry exists.
- Independent review. Several protocols carry the status `candidate_requires_review` or `candidate_requires_independent_review`. They were run and frozen in that state. No external reviewer sign-off is on file.
- Literature checks. The R23 README lists full-text checks L05 and L11 as open, and the R25B literature checks record several sources read only as abstracts or excerpts. Those literature files are manuscript development material and are left out of this edition; the open checks are unchanged.

## Rights questions

See `LICENSE_STATUS.md`. Code ownership, release permission, UTP data rights and ODbL compliance for a public release are all unresolved. The recovered archives are private review material, not a release.

## Stale statements inside archived files

Some archived READMEs describe an earlier state. They are kept as written. Examples:

- `archive/C2_reproducibility_v1/README.md` says W4 is "blocked by its topology issue". W4 was later completed (see `archive/W4_records/` and R18_21, R19).
- `archive/handover/00_START_HERE.md` says the C2 receipt-based reproduction is not self-contained. In this repository it is, after the restorations described above.
- `archive/R18_20_.../README_R18_18.md` describes the W4 design as draft. Later records freeze and complete it.
- `archive/packages/R22_UM_Regime_Audit_v1/README.md` says full W4 archive extraction is pending VM execution. The R22D UM exports and report record that it was later done on the VM.
- The C1 README says "W4 remains blocked on road topology", which predates the W4 campaign.
