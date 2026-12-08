# R21 — provenance review, v1 (private)

Status: archived source identities verified; public release not authorised. No simulation or frozen input was changed. This supplements R20; it is not a public deposit or an assignment of intellectual-property rights.

- `PROVENANCE.md`: evidence-based source and parameter register; source links and claim limits.
- `RELEASE_GATES.md`: candidate publication wording, file classes and outstanding approvals.
- `evidence/source_audit.json`: programmatically extracted metadata and 13 verified source-file hashes.
- `evidence/R20_VM_AUDIT_20261207T050823_4834.json`: exact live inventory report.
- `tools/verify_sources.py`: standard-library read-only archive verifier; use the retained C2 and UM ZIPs and R20 JSON. Outputs a new JSON only; no simulator imports.

Example from a directory containing the prior packages:
```
python3 tools/verify_sources.py --c2 C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip --um UGV_W4_Network_Inputs_v1.zip --r20 R20_VM_AUDIT_20261207T050823_4834.json --output r21_recheck.json
```

The original data are not duplicated. For the next review, confirm UTP acquisition and hotspot authorship/source, and who holds rights to release the research code. If original acquisition records cannot be recovered, state that limitation rather than regenerating or replacing the frozen data.
