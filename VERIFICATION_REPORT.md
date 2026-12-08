# Verification report

Edition `rev4-gh1`: the GitHub edition of frozen master revision 4 with the correction addendum applied (`EDITION.md`).
Run: `python scripts/run_all.py` and `python tests/run_negative_controls.py`, 8 December 2026 (Asia/Dhaka), Python 3.13.18, NumPy 2.5.3, SciPy 1.18.1, pandas 3.0.5, networkx 3.7, shapely 2.2.0, pyproj 3.8.0, Linux. Simulations launched: 0 (declared). Archive files changed by the run: 0 (measured).

The check of this edition on a fresh clone from GitHub is recorded in `UPLOAD_VERIFICATION.md`.

## Outcome

All five steps passed. Two checks could not run in this edition and are listed below; they are not counted as passed. Details are in `results/verification/`.

| Check | Result |
|---|---|
| Archive integrity, before and after the run | 582 files hashed before the first step and after the last; none added, removed or changed; no bytecode caches |
| Archived files against `PROVENANCE.csv` | 581 of 590 present and matching by SHA-256 and size; 9 left out of this edition, each matching its hash in `EDITION_EXCLUSIONS.csv`; no unlisted files |
| Original manifests (23 files, 1,548 entries) | 1,491 matched; 8 package containers recorded by hash and extracted; 1 documented exception; 40 absent as revision 4 manuscript exclusions; 8 absent as edition exclusions; 0 absent otherwise; 0 mismatched |
| Network inputs | UM and UTP figure-source graphs are the runtime graphs; the UM graph and depot registry match every W4 profile |
| W1, W2, W3, Stress from receipts (original C2 verifier) | 19,284 receipts, 101 fingerprints, 62,116 recomputed analysis values; maximum difference 0.0; every field equal to the archived C2 verification record |
| W4 from the endpoint export (original R19 script) | 3,072 receipt hashes reconciled; seed isolation confirmed; 6 of 6 expected outputs match (5 CSVs numerically, `verification.json` byte for byte) |
| Recovered evidence | UM inputs 15 of 15 hashes; UM static access re-derived byte-identical (537 rows); technical archive 768 members, 624 file checksums, 24 receipts; original `test_pilot.py` passed; R21 source audit, R18.13b independent audit and C1 export verifier (112 of 112) rerun with output identical to their frozen records; development records consistent |
| Summary tables | 13 of 13 comparisons in the pass decision reproduced |
| Negative controls (`tests/run_negative_controls.py`) | 8 of 8 gave the expected outcome: a deleted archive file, an altered byte, a tampered exclusion register, a disagreeing C2 record and a missing W4 reference output each made the relevant step fail; the archive snapshot detected added, removed and changed files; the summary step named the sensitivity exception |

### Not run in this edition (not counted as passed)

| Check | Reason | In the frozen master |
|---|---|---|
| C2 deposit container | The 82 MB container is a duplicate of `archive/C2_reproducibility_v1/` and is left out (`EDITION_EXCLUSIONS.csv`) | Passed: hash matches the value in R22D `reproduce.py`; 204 of 204 members identical |
| R22D comparative reproduction | The original R22D `reproduce.py` requires that container by hash | Passed: 4 of 4 outputs byte-identical |

### Exception reported separately (not in the pass decision)

The robustness table rebuilt from receipt-derived seed contrasts differs from the frozen table in three UTP Wilcoxon p-values, by up to about 28% relative. Float noise near 1e-14 splits tied absolute values; every p-value stays below 1e-10. The frozen table is reproduced exactly from the archived contrasts.

## Headline numbers recomputed

Unserved requests per 100, change from 1/2/3 to 2/2/2 ports:

| Network | Even fleet | Uneven fleet | Interaction |
|---|---|---|---|
| UTP, from receipts | −0.765 (98.75% CI −0.921, −0.609) | +0.476 (0.320, 0.631) | +1.240 (95% CI 1.091, 1.390) |
| UM, from endpoint export | −0.582 (97.5% CI −0.727, −0.436) | +0.443 (0.318, 0.568) | +1.024 (95% CI 0.875, 1.174) |

These equal the frozen values.

## Content screening before upload

- Manuscript material: none. Revision 4 already left out 36 manuscript files (`EXCLUDED_MATERIALS.csv`); this edition also leaves out eight manuscript development files (`EDITION_EXCLUSIONS.csv`).
- Credentials: every file, and every member of every ZIP archive including nested ones, was scanned for private keys, cloud and GitHub tokens, API keys and password assignments. None found; no credential-like file names.
- Personal and institutional data: the OpenStreetMap-derived UM feature data contain 40 public contact addresses of university departments (`um.edu.my`), as tagged in OpenStreetMap. Frozen records contain absolute paths of the original virtual machine's user directory; they are kept because editing them would change recorded hashes.
- File sizes: the largest file is 23.6 MB (W1 receipts); no file is near GitHub's 50 MB warning or 100 MB limit, so Git LFS is not used.

## Not verified

Unchanged from revision 4 (`MISSING_MATERIALS.md`): raw run folders and raw W4 receipts, which stayed on the original VM; the original W2 port-queue extractor; 780 protected historical files checkable only on the VM; runtime parity with the VM; UTP input lineage; the exact UM query text; field calibration; outside preregistration; external review; rights clearance.
