# Reproducibility

## Requirements

Python 3.13 (3.11 or later should work) with NumPy, SciPy and pandas (`environment/requirements.txt`), on Linux or macOS. No network access and no simulator run are needed.

```
git clone https://github.com/SaraSsabila-19/ugv-port-placement-research.git
cd ugv-port-placement-research
python -m pip install -r environment/requirements.txt
sha256sum -c SHA256SUMS.txt                 # every file against the manifest
python verification/verify_all.py           # all checks, about 10 s
python verification/run_negative_controls.py  # the checks must fail on damaged copies and damaged archives, about 2 min
python analysis/make_tables.py --out /tmp/tables   # rebuild the result tables
```

`verify_all.py` prints `ALL PASSED` only if every check that ran passed and no file changed during the run. Checks that need external data are listed as not run and never counted as passed.

## What the checks establish

| Section | Checks | Evidence level |
|---|---|---|
| checksums, provenance | Every file against `SHA256SUMS.txt` and `provenance/FILE_PROVENANCE.csv`; every frozen file keeps the hash it had at its origin | file identity |
| manifests | All entries of the 9 original checksum manifests: each file is in the repository (matched by hash), held externally, or excluded with a reason | completeness of the record |
| w5 | The ten registered contrasts of Experiments 1–3 recomputed from the 7,248-row endpoint table, against the frozen analysis within 1e-9; Experiment 1 unserved levels | recomputed from endpoints |
| t1d | All 1,536 receipts against the endpoint table (file hash, ID, unserved count, canonical hash, phase); both registered contrasts recomputed | recomputed from receipts |
| w9 | The archived independent recomputation of Experiments 4 and 5 rerun on a temporary copy; its output must be byte-identical to the archived output | recomputed from endpoints |
| w4 | 128 seed contrasts and the primary interaction recomputed from the W4 endpoint export; the reproduced analysis compared with the historical analysis value by value; audit flags; designation record | recomputed from endpoints |
| ledger | The 31,296-row historical ledger against the reconciliation record; its 1,536 T1D receipt hashes against the receipts | file identity |
| accounting | Seeds and episodes per experiment and network (manuscript Table 3); 282 seeds; 15,504 episodes; no W4 seed or reproduction episode in the count | recomputed |
| register | The 46 claims of the article as recorded for release 1.0.0; every cited path exists | consistency |
| tables | `results/tables/` rebuilt from the frozen outputs, byte for byte | consistency |
| w9 (receipts) | The STEP06 manifest names exactly one receipt per W9 job, with the SHA-256 recorded in `COMPLETE.json`; endpoint job IDs equal the bound registries | consistency |
| release | The Zenodo DOI, once recorded, is the same in README.md, CITATION.cff and docs/external_data.md, and every download URL points into that record | consistency |
| external | With `--external`: every required archive verified by container SHA-256 and size and, where a member list exists, every member by path and SHA-256, with nothing missing, altered, duplicated or added; a wrong file under an expected name fails; W5 endpoints against all 7,248 receipts; W5 ledger rows; all 6,720 W9 receipts against the bound job registry | recomputed from receipts |

What they do not establish: that the receipts match the raw run folders that stayed on the original machines; runtime parity with those machines; field validity of the model. The mechanism diagnostics and energy-screen inputs were extracted from the raw W5 archives on the author's machine and are checked by hash only.

## Rerunning the analyses

The frozen analysis scripts are in `analysis/`. Several expect the folder layout of the package they came from; read the header of each script. The verification script shows the layout it rebuilds for the W9 recomputation. The publication build `analysis/w5/build_results.py` and the external and energy-screen analyses also need the ESOGU-ML5EV dataset (`docs/external_data.md`).

## Rerunning the simulator

Not needed to verify any result, and not done for this repository. The engines, runners and frozen configurations are complete enough to re-execute a campaign. That is how the W4 computational reproduction was made: with the frozen specification, seeds and workloads of W4, run on engine A under the runtime in `environment/simulator_runtime/`. Re-executing a campaign makes a new dataset, which must be compared with, never pooled with, the archived one.
