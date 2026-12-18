# W4 reproduction designation

Version 1.0, Stage 9r3, 2026-12-17. The machine-readable copy is `W4_reproduction_designation.json`.

This record sets names and roles only. It moves, renames, overwrites and deletes nothing. No result, hypothesis or statistical procedure changes.

## Designation

- In the manuscript and supplement, the run formerly called W10 is the **W4 computational reproduction**.
- Its records form the **reproduced W4 dataset**, designated the authoritative, presently auditable W4 execution dataset. The original W4 raw receipts are unavailable, so these are the W4 records that can be audited today. The designation does not make the reproduction the original execution, and it does not make W4 evidence for any inference in the paper.
- The archive identifier **W10** stays in file names, checksum lists and audit records. Renaming those files would break checksum verification and the audit trail.

## Historical W4 evidence (kept unchanged)

| Item | Value |
|---|---|
| Ledger rows | 3,072 confirmatory, 96 pilot |
| Original raw receipts | Unavailable; only their hashes in the completion indexes remain |
| Confirmatory completion index | `88075231605d027cd136d6f6d101d06827619fcc2da888e0fa11c8f6f12a333a` |
| Pilot completion index | `21986c89b870d871b3552ebd43ed724d86047db2798ea8921af3abdfa701eea1` |
| Historical analysis (R18_20) | `e944e7b5dda5c1a269808b3c6cf9527845328bb2752487e8b947446fe9aa087c` |
| Endpoint export (`w4_job_endpoints.csv`, research repo) | `3a45ff9834b481b36b330a9057cb0e8b2d86d90de6c2df9e81ebf90a06535c9f` |
| Historical reconciliation | `531929679b145a941b0997413ba71b6195040e9860bc7169bb5623e890d3c8c5` |

The approval records and candidate review archives are listed with their hashes in the JSON record, as given in `W10_SHA256SUMS.txt`.

## Reproduced W4 dataset (archive identifier W10)

| Item | Value |
|---|---|
| Episodes re-executed | 3,168 (3,072 confirmatory, 96 pilot) |
| Confirmatory endpoint records matched exactly | 3,072 |
| Payload hashes rechecked | 110,592 |
| Recorded statistical values reproduced | 693, zero discrepancies at absolute tolerance 1e-9, zero relative tolerance |
| Pilot endpoints compared with the archive | No; the audit reports no such comparison |
| `W10_REPRODUCED_ANALYSIS.json` | `e593a98168248fb6da1ff569add63d8db8229fc7d234240683e26c24e9e7c3cc` (verified here) |
| `W10_STATISTICAL_AUDIT.json` | `88cac923d51d4f0f66b628ed19d64595b3c6f19dc8c8dc93f425d338cdbbdbf7` (verified here) |
| `W10_FULL_EVIDENCE.tar.gz` | `456ae8ec88b3e226b30ce037814ee53893c079f19014d4bfb7d347c75382791a` (listed; not in this workspace, not rehashed) |
| `W10_SHA256SUMS.txt` | `c8cddb4c5e377a590998a20cc7b83e0e672e14e839cabbd9f3f985ee9dbd96a9` |
| Author backup, as reported | `/media/sf_New_folder/Depot technical/W10_FINAL_EVIDENCE_20261217_IBTAK6/` (not accessed or changed here) |

## Rules

1. Keep the historical W4 records unchanged, beside the reproduced dataset.
2. Never pool original and reproduced observations.
3. Neither enters the confirmatory inference (15,504 episodes from 282 seeds).
4. The reproduction does not recover the original receipts, show raw-byte equivalence, replicate the work independently, add a sample or validate it empirically.

## Identifier map

| Manuscript term | Archive identifiers |
|---|---|
| W4 campaign, historical W4 records | W4; R18_19 (pilot); R18_20 (confirmatory); `original_evidence/*` |
| W4 computational reproduction, reproduced W4 dataset | W10; `W10_FULL_EVIDENCE`; `W10_REPRODUCED_ANALYSIS`; `W10_STATISTICAL_AUDIT`; `W10_SHA256SUMS`; `W10_FINAL_EVIDENCE_20261217_IBTAK6` |
| Manuscript files `W10_RINENG_*` | Name of the manuscript work package, not the campaign |

To put this into the research archive, copy both files next to `W10_SHA256SUMS.txt` in the backup folder, and into the research repository if you keep provenance records there. Leave the existing files as they are.
