# External correction addendum to master revision 4

This addendum records the defects found by the independent audit of the frozen private master `ugv-port-placement-research`, revision 4, and the corrections prepared for the next, reviewer-facing revision. It sits outside the master. Revision 4 is not modified by it, and the 168 MB master ZIP was not rebuilt.

Prepared 8 December 2026 (Asia/Dhaka) in response to `source/UGV_rev4_Independent_Audit.md`.

## Frozen items this addendum refers to

| Item | SHA-256 | Changed by this addendum |
|---|---|---|
| Master ZIP `ugv-port-placement-research_master_rev4.zip` (167,974,587 bytes) | `59b8ac4b9ae3c087f96e34eead3b55157d31e6ff43be8784b372b4c080dc251d` | No |
| `SHA256SUMS.txt` inside the master | `b7b0e747d7df4fffb90cea0bfebc7d417d4b72988d700108e33a076913a37f47` | No |
| Audit bundle `ugv-port-placement-research_audit_rev4.zip` | `f3edaca4677c221532d56b1b3fd1abd901f1d0406a51aad293a3de541536eb77` | No |
| `AUDIT_SHA256SUMS.txt` inside that bundle | `a2485421c95bfb23a124b3cfd5544054739221d4e71fda28957106f5ce2c20d2` | No (recorded here as the external reference that bundle lacked) |

Both ZIP hashes were recomputed after all tests in this addendum and are unchanged.

## What the audit confirmed

The audit accepts revision 4 as the frozen private master, subject to its documented limits. It independently recalculated the six main intervals (largest absolute difference 2.22e-16), the 256 per-seed interactions, the inventory (634 paths), the provenance hashes (590 of 590), and 574 original package members against the master manifest. None of the findings below changes a frozen number or a frozen file.

## Defects and corrections

The full record, with how each item was confirmed and tested, is in `DEFECT_REGISTER.csv`.

| ID | Finding | Confirmed here | Correction (not applied to revision 4) |
|---|---|---|---|
| C-01 | The audit-bundle checker misses a deleted copy | Yes: deleting `master/README.md` still gives PASSED. An added file was already caught. | Exact set equality between copies present and inventory rows marked for the bundle; byte sizes; unique inventory and manifest keys; a complete self-manifest; optional check of the self-manifest against an external hash; exact member set of the master ZIP |
| C-02 | Null results worded as absence | Yes: C19 says the admission rule "does not change" the port effect; the README says W1 at 100 requests "showed no effect" | "No statistically detectable … under the tested conditions; the interval includes zero and does not establish equivalence", with each interval stated |
| C-03 | `verify_campaigns.py` ignores disagreement with the archived C2 record | Yes: with that record altered for W2, the script exits 0 | Disagreement, a missing field or a missing record fails the step |
| C-04 | `reproduce_w4.py` can pass with fewer reference files | Yes: with one archived R19 table removed, the script exits 0 | Six named outputs required (five CSVs compared numerically, `verification.json` byte for byte); missing, unregenerated or extra files fail |
| C-05 | `run_all.py` declares, rather than measures, that the archive is untouched | Yes, by reading the script | Every archive file is hashed before and after the run; any change or bytecode cache fails it. The no-simulation statement stays as a labelled declaration. |
| C-06 | The sensitivity-only exception is not named in the machine-readable summary | Yes: 14 comparisons recorded, 13 in the pass decision, 1 sensitivity-only, and `SUMMARY.json` does not mention it | The summary lists the counts and names each exception with its differing values; `run_all.py` carries them into `SUMMARY.json` |

### Wording corrections (C-02), before and after

| Location | Revision 4 | Corrected |
|---|---|---|
| README, results paragraph | "Changing charger admission from first-come to lowest-charge-first had no detectable effect (W3). At 100 requests with the baseline energy model, port balancing showed no effect (W1)." | "Changing charger admission from first-come to lowest-charge-first produced no statistically detectable charging-priority × port-allocation interaction under the tested conditions (W3); the interval includes zero and does not establish equivalence. At 100 requests with the baseline energy model, port balancing had no statistically detectable effect (W1); that interval also includes zero." |
| Claims register, C19 | "W3: admission rule does not change the port effect" | "W3: no statistically detectable charging-priority × port-allocation interaction under the tested conditions (−0.010, 95% CI −0.030, 0.009); the interval includes zero and does not establish equivalence" |
| Claims register, C22 | "W1: no detectable port effect at 100 requests with E0" | "W1: no statistically detectable port effect at 100 requests with E0 (−0.021, 99.17% CI −0.105, 0.063); the interval includes zero and does not establish equivalence" |
| Claims register, closing paragraph | "C19 and C22 (null effects)" | "C19 and C22 (intervals that include zero; not evidence of equivalence)" |

The CSV register carries the same changes in the `finding` and `notes` fields of C19 and C22.

### Observation, no change (N-01)

The audit says the documented 13 summary checks include the sensitivity comparison. The revision 4 record (`results/verification/summary_reproduction.json`) holds 14 comparisons: the 13 in the pass decision, all reproduced, and one sensitivity-only comparison reported separately. The figures in the revision 4 README and verification report ("13 of 13 checks reproduced", plus the separately described sensitivity check) agree with that record. C-06 makes the counts explicit in the machine-readable output.

## Test evidence

`tests/run_correction_tests.py` ran every case on scratch extractions of the frozen ZIPs and recorded the revision 4 tool and the corrected tool on the same input. Results are in `test_results/correction_test_results.json`.

| Group | Cases | Revision 4 tool | Corrected tool |
|---|---|---|---|
| C-01 audit checker, unchanged bundle with master ZIP | 1 | passes | passes |
| C-01, tampered bundles | 9 | passes 5 of them (two deleted copies, unlisted top-level file, duplicated self-manifest entry, wrong external hash); fails 4 | fails all 9 |
| C-03, altered archived C2 record | 1 | passes | fails |
| C-04, missing R19 reference table | 1 | passes | fails |
| C-05, archive snapshot detects added, removed and changed files | 1 | no such check | detects all three |
| Full corrected suite on an unmodified scratch master | 1 | n/a | all 5 steps pass; 591 archive files hashed before and after, unchanged; 12 of 12 result tables byte-identical to the frozen master; the Wilcoxon sensitivity exception listed by name |
| Frozen ZIP hashes after all tests | 1 | n/a | unchanged |

All 15 cases gave the expected outcome. No simulation was run.

## Interim use with revision 4

Until the next revision exists, the revision 4 audit bundle can be checked with the corrected checker from outside the bundle, which closes C-01 for audits of revision 4 without touching it:

```
python corrected_files/audit_bundle/verify_audit_bundle.py \
    --bundle <extracted>/ugv-port-placement-research_audit \
    --bundle-manifest-sha256 a2485421c95bfb23a124b3cfd5544054739221d4e71fda28957106f5ce2c20d2 \
    --master-zip ugv-port-placement-research_master_rev4.zip
```

The checker inside the revision 4 bundle should not be relied on to detect missing files.

## For the next revision

1. Start from an extraction of the revision 4 master. Apply the files in `corrected_files/` at the same paths (the checker goes into the new audit bundle, not the master). `diffs/` shows each change against revision 4.
2. Update the documents that describe the corrected behaviour: `VERIFICATION_REPORT.md` (its statement "Files written inside `archive/`: 0" becomes the measured archive check), `REPRODUCIBILITY.md` (new failure conditions for the campaign and W4 steps, the archive check, the exceptions list) and the audit bundle's `AUDIT_README.md`.
3. Do not change anything under `archive/`.
4. Rerun `scripts/run_all.py`, rebuild the checksum manifest, freeze with a new record, and build a new audit bundle whose self-manifest hash is recorded in that freeze record.
5. Carry forward the open items: rights, code ownership and ODbL obligations before any public release (N-02), and a full independent audit with the master ZIP in the auditor's hands (N-03).

## Contents of this package

| Path | What it is |
|---|---|
| `CORRECTION_ADDENDUM_rev4.md` | This addendum |
| `DEFECT_REGISTER.csv` | Six corrections and three recorded observations, with confirmation, affected files, fix, test and status |
| `source/UGV_rev4_Independent_Audit.md` | The independent audit report, as received |
| `corrected_files/` | Corrected versions, at repository paths, retained for the next revision |
| `diffs/` | Unified diffs of each corrected file against revision 4 |
| `tests/run_correction_tests.py` | The test script |
| `test_results/` | Test outcomes, and the corrected suite's `SUMMARY.json` and `summary_reproduction.json` |
| `SHA256SUMS.txt` | Checksums of every other file in this package |
