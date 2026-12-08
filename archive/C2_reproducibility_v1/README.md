# C2 — Reproducibility deposit v1 (PRIVATE REVIEW, 4 December 2026)

Status: offline reconstruction complete; full original-VM reproduction and public deposit NOT complete. No simulation authorised or launched. Original archives unchanged.

## Contents
- `campaigns/{W1,W2,W3,Stress}`: byte-exact protocol, checksum, completion receipt, analysis plan, final analysis, every protocol-fingerprinted input and source file, and receipt archives. Supporting logs retained where available. Stress receipts were repackaged from the original individual JSON files; JSON bytes are unchanged.
- `protected_objects/`: additional historical objects recovered by exact SHA-256, stored by digest rather than their original absolute paths. The inventory gives mapping and source archive/member. Matching bytes do not prove the live original file is intact.
- `supporting/`: C1 post-hoc code and outputs (with declared missing original port-queue extractor), historical development and mechanism evidence, W4 inputs (NOT a completed campaign).
- `evidence/`: fingerprint and dependency inventories, offline campaign verification, seed-pool overlap check, environment and missing original VM file list.

## Reproduce the offline audit
Use a Python environment with NumPy and SciPy (see evidence/offline_environment.json). From the extracted deposit directory:

```
sha256sum -c SHA256SUMS.txt
for c in W1 W2 W3 Stress; do python tools/verify_campaign.py "$c" || exit 1; done
```

The verifier checks all 101 fingerprint entries, frozen protocol/plan/completion links, 19,284 receipts (15,432 W1–W3 plus 3,852 Stress), job identity, trial-seed assignment, canonical pairing, receipt-level backend source hashes, complete inference grids and all returned values of the archived analysis compute functions. Numeric comparison uses absolute tolerance 1e-8 and relative tolerance 1e-9. The observed maximum discrepancy was zero in each campaign in the offline environment. The original analysis entry points are NOT invoked; those require raw result folders, original paths and lock checks, and may write outputs. This is a receipt-based numerical reproduction, not a fresh simulation replay or raw-data extraction verification. Historical replay receipts are included, not newly executed.

## Remaining VM dependencies
780 distinct missing protected path/hash entries remain. The `VM_missing_protected_files.csv` list is deduplicated across campaigns. To audit on the original Ubuntu VM, extract the review deposit outside the project tree and run `python3 tools/check_vm_dependencies.py` there. This is read-only; no repair, deletion or simulation is attempted. Do not copy objects over historical files. Original absolute paths are retained to preserve the frozen evidence. The per-run raw result folders are not supplied; raw checksums in receipts are only recorded, not independently rehashed here. Original post-hoc queue extraction code, raw data, complete earlier seed-source inventory, actual runtime/environment parity and source licensing review remain pending. Review original environment and logs before any separate execution approval.

## Release boundary
This is a private review package, not a public archive or manuscript supplement. The frozen sources retain original personal paths; do not redact in-place because that changes hashes. Prepare a separate public release with appropriate access permissions, licensing/attribution, path handling and sensitive-data review. W4 is separately staged and blocked by its topology issue; no graph corrections or experimental decisions are made here.
