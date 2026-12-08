# Environment

`requirements.txt` lists what the verification scripts in `scripts/` need. They use the Python standard library plus NumPy, SciPy and pandas. Nothing else is installed or imported.

The archived campaign analysis code (`archive/C2_reproducibility_v1/campaigns/*/analyze.py`) imports `fcntl`, so the campaign verifier runs on Linux or macOS and not on native Windows.

The simulator itself is not run by anything in this repository. The original runtime environment of the Ubuntu VM is recorded, not reproduced:

| Record | Location |
|---|---|
| Offline verification environment used for C2 | `archive/C2_reproducibility_v1/evidence/offline_environment.json` |
| R19 reproduction environment | `archive/packages/R19_Cross_Network_Results_v1/environment.json` |
| Frozen pip freeze of the historical simulator environment | `archive/R18_20_W4_Confirmatory_Candidate_v1/preflight/historical/requirements-freeze.txt` |
| Environment of the latest run of `scripts/run_all.py` | `results/verification/SUMMARY.json` |

Matching package versions does not establish runtime parity with the original VM. That parity check was never completed (see `MISSING_MATERIALS.md`).
