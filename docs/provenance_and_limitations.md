# Provenance and limitations

## How this repository was assembled

Release 1.0.0 consolidates the verified evidence of the study into one structure. Every frozen file was copied byte for byte from the delivered packages or from earlier editions of this repository. `provenance/FILE_PROVENANCE.csv` records, for each file, its SHA-256, its licence and the package and path it came from. Files written for this release (documentation, licences, `analysis/make_tables.py`, the verification scripts, generated tables) are marked as such. `provenance/build/` holds the script that writes the generated files and the checksum manifest, the W9 archive assembler, and the script that records the release DOI.

Files were moved into the structure of this release, and many were given clearer names (engines, hotspot files, protocols whose file names still contained "DRAFT", the timestamped W4 analysis). The bytes are unchanged, and the `origin` column gives each file's original package and path.

Not included: manuscripts and their sources, review reports, development notes, superseded documentation, duplicate copies, and test scaffolding. The earlier editions of this repository (rev4-gh1 and the rev5-stage9r3 review revision) and the frozen private master of revision 4 are retained in the author's protected archive.

## Historical campaigns

Campaigns W1, W2, W3, Stress and W4 preceded the final study and informed its planning. They are not part of the confirmatory inference. The repository keeps what the final study relies on: the 31,296-row ledger of accepted historical executions with seeds and receipt hashes (`data/historical/`), its reconciliation record (`provenance/HISTORICAL_RECONCILIATION.json`), and the W4 configuration, endpoint export and analysis. The historical W1–W3 and Stress receipts are in the protected archive.

## W4 computational reproduction

The original W4 campaign (UM; 3,072 confirmatory and 96 pilot episodes) has approval records, a completion index, an endpoint export and an analysis, but its raw execution receipts are not available. All 3,168 episodes were re-executed with the frozen W4 specification, seeds and workloads under a new release, which produced its own receipts. The re-execution reproduced all 3,072 confirmatory endpoint records exactly and the 693 recorded statistical values within an absolute tolerance of 1e-9. Exact here means that each of the 3,072 records has the same job identity, the same completed and unserved request counts and the same canonical workload hash as the historical export. It does not extend to receipt hashes: the reproduction wrote new receipts, the historical receipt hashes in the export belong to the unavailable original receipts, and no raw-byte equivalence is claimed. The 96 pilot episodes were re-executed but not compared with archived pilot endpoints.

The reproduced dataset is designated the authoritative, presently auditable W4 execution dataset (`experiments/w4_computational_reproduction/`). That designation concerns auditability. The reproduction is not the original run. It does not recover the original receipts or show raw-byte equivalence with them. It is never pooled with the original records, and it is not independent evidence. Its files keep the archive identifier W10 so that their hashes can be verified.

## Limitations

- No target-vehicle validation. Demand is synthetic, horizons are short (30 minutes) and the two campus networks are fixed. Energy parameters are assumptions or analogues; the effective rolling coefficient of Experiment 4 is fitted from another vehicle's data.
- Experiments 4 and 5 use greedy assignment and the baseline selector only. Port counts carry no cost basis.
- The UTP certification in Experiment 5 lies close to its margin (upper bound 0.496 pp against 0.5 pp). At a 0.25 pp margin UTP is unresolved.
- Energy-band results describe the tested SOC grid points only; they do not identify a continuous threshold. Exact invariance in 16 tested seeds is not equivalence in the seed population. An SD floor of 0.222 pp gives model-based intervals around exact zeros.
- Protocols were frozen by SHA-256 inside the project before each confirmatory stage, without an outside registry. Approvals are internal, unsigned records.
- Protocol, code and repository reviews were internal; no external peer review took place before publication.
- Receipts are checked against endpoints and ledgers, not against the raw run folders, which stayed on the original machines.
- Two final figures (Figure 2, the allocation-cell means, and the network-model figure) have no surviving build script; they are kept as frozen outputs. Figures 1, 3 and 5 come from `analysis/w5/build_results.py`, Figure 6 from `analysis/figures/make_F6_energy_band_ports.py`.
- 25 files of the W9 v0.3 release are held by the author: the seed-reconciliation outputs behind the 1,355-value seed exclusion union, the release lock, a STEP03 patch, test scripts and logs, and review notes (`provenance/ORIGINAL_MANIFEST_COVERAGE.csv`).

## Personal information

No credentials, keys, e-mail addresses or host names are present. Frozen records contain absolute paths of the machines that produced them, including the author's user name; they are kept unchanged so that their hashes remain valid. The OpenStreetMap-derived UM features contain public contact tags of university departments.
