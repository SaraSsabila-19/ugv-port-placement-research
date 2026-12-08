# Independent audit — UGV private master revision 4
## Decision
Accept revision 4 as the frozen private research master, subject to the documented limits. This is a compact-bundle, source-manifest and seed-level audit, not independent possession or a full rerun of the 167,974,587-byte master. Do not change the frozen ZIP. Public release is not approved.
## Inputs and identity
- Audit ZIP SHA-256: `f3edaca4677c221532d56b1b3fd1abd901f1d0406a51aad293a3de541536eb77`.
- Master ZIP SHA-256 (declared in supplied freeze record, not independently hashed here): `59b8ac4b9ae3c087f96e34eead3b55157d31e6ff43be8784b372b4c080dc251d`.
- Master manifest hash independently verified: `b7b0e747d7df4fffb90cea0bfebc7d417d4b72988d700108e33a076913a37f47`.
- Provenance CSV hash independently verified: `d121ea15fc7ac4070483d24fb0351ec9d34ca1909fe16382e1e914c2102b605d`.
## Executed checks
| Check | Result |
|---|---|
| Compact ZIP CRC integrity | 74 entries, pass |
| Embedded vs separately uploaded freeze record | Byte-identical |
| Supplied standalone checker | Exit 0 |
| Inventory unique paths | 634/634 |
| Master manifest entries | 633 |
| Copied files against inventory and manifest | 68/68 |
| Inventory exclusions | 566 |
| Provenance row hashes vs master manifest | 590/590 |
| Original manifest lines in audit bundle | 1,548 across 23 files |
| Original package members independently hashed vs master manifest | 574/574 |
| Excluded original members encountered | 35/35 hash matches in exclusion register |
| Original C2 container vs recorded master entry | Exact SHA-256 match |
| Seed blocks | 128 per network, no cross-network overlap |
| Per-seed interaction identity | 256/256 exact |
| Six main confidence intervals | Maximum absolute difference 2.22e-16 across mean, SD and endpoints |
| Tampered README negative control | Correctly rejected (exit 1) |
| Deleted README negative control | Incorrectly passed (exit 0, 67 copies) |
| New simulations | 0 |

Original package comparison (actual member bytes read from previously supplied ZIPs; master-side hashes from frozen inventory):
| Package | Matching members | Excluded members | Mismatches |
|---|---:|---:|---:|
| `C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip` | 204 | 0 | 0 |
| `R18_20_W4_Confirmatory_Candidate_v1_REVIEW.zip` | 156 | 0 | 0 |
| `R23_Publication_Assets_v1_REVIEW.zip` | 68 | 4 | 0 |
| `R19_Cross_Network_Results_v1_REVIEW.zip` | 24 | 0 | 0 |
| `R22D_Comparative_Evidence_v1_REVIEW.zip` | 21 | 3 | 0 |
| `R25B_Final_Followup_v1_REVIEW.zip` | 39 | 18 | 0 |
| `R21_Provenance_Review_v1_REVIEW.zip` | 7 | 0 | 0 |
| `R22_UM_Regime_Audit_v1_REVIEW.zip` | 15 | 1 | 0 |
| `R22C_Methodology_Corrections_v1_FIX2_REVIEW.zip` | 21 | 6 | 0 |
| `R18_21_W4_Results_Audit_v1_REVIEW.zip` | 9 | 0 | 0 |
| `R22B_Novelty_Audit_v1_REVIEW.zip` | 10 | 3 | 0 |

## Independently recalculated primary and secondary contrasts
Units: unserved requests per 100. Two-sided paired t intervals over included seed-level contrasts, at recorded confidence levels.
| Network | Contrast | Estimate | Lower | Upper |
|---|---|---:|---:|---:|
| UTP | equal_fleet | -0.764756944 | -0.920944113 | -0.608569776 |
| UTP | unequal_fleet | 0.475694444 | 0.320028963 | 0.631359926 |
| UTP | interaction | 1.240451389 | 1.090734059 | 1.390168718 |
| UM | equal_fleet | -0.581597222 | -0.726789393 | -0.436405052 |
| UM | unequal_fleet | 0.442708333 | 0.317689043 | 0.567727624 |
| UM | interaction | 1.024305556 | 0.874783801 | 1.173827310 |

## Findings requiring an external correction or future release revision
1. **Confirmed checker defect:** `verify_audit_bundle.py` loops over files that exist under `master/`, without comparing that set against inventory rows marked `in_audit_bundle=yes`. In an isolated extracted copy, deletion of `master/README.md` returned PASSED with 67 copies. Enforce exact set equality, unique inventory and manifest keys, recorded byte sizes, and the self-manifest entry hash. Include missing-file and unexpected-file tests as well as mutation tests. Keep revision 4 untouched.
2. **Scientific wording:** claim C19 in both claims registers says the charging-priority rule does not change the port effect. The interval includes zero, so use “no detectable charging-priority × port-allocation interaction under the tested conditions; the interval includes zero and does not establish equivalence.” README W1 wording “showed no effect” should likewise be “no statistically detectable effect.” Frozen numbers are correct.
3. **Additional code hardening (source inspection, not an executed failure test):** `verify_campaigns.py` records comparison booleans against the archived C2 report but does not incorporate disagreement into its return code. `reproduce_w4.py` checks whichever reference CSVs exist, not an explicit expected set of five, allowing a vacuous match if the references are absent. In a future release require all expected outputs and identity comparisons to pass. `run_all.py` labels archive_written=False and simulations_run=0 directly; consider a pre/post archive hash check rather than treating these declarations as measured proof.
4. **Scope and reproducibility reporting:** the Wilcoxon sensitivity is documented and does not alter inference. The recorded summary check excludes a sensitivity-only discrepancy from the pass decision; report the exception explicitly rather than claiming every statistic is identical. The documented 13 checks include the sensitivity comparison. Some Table S3 weight fields are copied; the full master suite is not rerun here.
5. **Rights and public release:** keep private. Resolve code ownership, permissions and geographic attribution/ODbL obligations before producing a separately versioned public release. Existing third-party data rights are not overridden by the repository licence-status file.
## Remaining evidence limits
- The full 634-file master ZIP was not supplied in this turn. Its container hash, actual 566 omitted file contents, and full five-step suite have not been independently checked in this audit. The 574 original member comparisons establish agreement with recorded manifest hashes, not actual master bytes for omitted files.
- Historical raw folders and W4 receipt payloads are VM-only. Earlier VM presence and selected payload hash checks are not equivalent to a fresh full raw-data rehash. The 780 protected dependencies were previously reported verified on the VM, not independently rechecked here.
- Missing historical port-queue extractor, incomplete UTP lineage and two recovery packages lacking earlier independent container fingerprints remain documented limitations. No new simulation is warranted by these findings.
- The master intentionally excludes manuscript sources and review records. Keep the latest manuscript package separately. Remaining full-text literature and author declaration gates are unaffected.
## Final recommendation
Freeze revision 4 unchanged; attach this note outside the master. No further repository construction or Ubuntu work is necessary for the current private manuscript review. Fix verifier completeness and null-result language before a reviewer-facing or public release, with a new version and separate freeze record. A full independent master audit remains conditional on access to the actual master archive.
