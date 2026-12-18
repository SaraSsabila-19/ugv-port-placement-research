# UGV fleet and charging-port alignment

Simulator, experiment data, analysis code and verification tests for the study *Fleet–charging port alignment under battery-constrained stress: a prespecified matched-simulation study on two campus networks*.

Twelve autonomous electric ground vehicles and six charging ports serve campus ride requests on two road-network models, Universiti Teknologi PETRONAS (UTP) and Universiti Malaya (UM). The study tests whether aligning where vehicles are based with where charging ports are placed changes how many requests go unserved when batteries are low.

**Version 1.0.0.** Code under the MIT licence; data, results and documentation under CC BY 4.0; OpenStreetMap-derived network files under ODbL 1.0 (`LICENSE`, `LICENSE-DATA.md`). Please cite as in `CITATION.cff`.

## Results

Unserved requests in percentage points (pp). Matched seeds are the independent units; intervals are familywise.

| Experiment | Question | UTP | UM |
|---|---|---|---|
| 1 | Opposed minus aligned fleet–port concentration, 25% initial SOC | +2.503 [2.201, 2.806] | +1.628 [1.377, 1.879] |
| Directed routing | Experiment 1 mismatch with directed routing | +2.587 [2.342, 2.832]; routing interaction +0.222 [−0.103, 0.547], unresolved | – |
| 2 | Change in the fleet × port interaction from 25% to 75% SOC; from 100 to 200 requests | −0.803 [−1.242, −0.364]; +0.464 [0.200, 0.729] | −1.253 [−1.662, −0.844]; −0.313 [−0.646, 0.019] |
| 3 | Queue-pressure station selector instead of the baseline selector | queues reduced; no service benefit demonstrated | same |
| 4 | Mismatch at tested SOC grid points around calibration-derived energy bands | positive below the band, no difference in any of 16 seeds above it, in all four network × energy-model conditions | same |
| 5 | Smallest opposed port capacity certified non-inferior to the aligned six-port reference | 11 ports | 10 ports |

Experiment 1 unserved levels: 17.59% aligned and 20.10% opposed on UTP; 50.65% and 52.28% on UM. In Experiment 4, a higher effective rolling coefficient increased the mismatch at a shared SOC by 0.181 pp (UTP) and 0.146 pp (UM). Energy-band results describe the tested grid points only; they do not identify a continuous threshold. Machine-readable tables are in `results/tables/`. All 46 claims of the article, with the files and checks behind each, are in `CLAIMS_TO_EVIDENCE.csv`.

Inference rests on **15,504 confirmatory episodes from 282 independent seeds**. The **W4 computational reproduction** re-executed all 3,168 episodes of an earlier campaign, reproducing its 3,072 confirmatory endpoint records exactly and 693 recorded statistical values within 1e-9. Exact here means that each of the 3,072 records has the same job identity, the same completed and unserved request counts and the same canonical workload hash as the historical export. It does not extend to receipt hashes: the reproduction wrote new receipts, the historical receipt hashes in the export belong to the unavailable original receipts, and no raw-byte equivalence is claimed. The reproduced dataset (archive identifier W10) is the designated, presently auditable W4 dataset; its raw evidence is the externally hosted `W10_FULL_EVIDENCE.tar.gz`. It is kept separate: it is not part of the inference and not independent evidence (`docs/provenance_and_limitations.md`).

## Quick start

```
git clone https://github.com/SaraSsabila-19/ugv-port-placement-research.git
cd ugv-port-placement-research
python -m pip install -r environment/requirements.txt
sha256sum -c SHA256SUMS.txt
python verification/verify_all.py              # integrity, provenance, every result recomputed
python verification/run_negative_controls.py   # the checks fail on damaged copies
```

`verify_all.py` recomputes the registered estimates from the endpoint data and receipts and compares them with the frozen analyses, rebuilds the tables, checks the sample accounting and the claim register, and confirms that no file changed during the run. Nothing here runs the simulator. Details: `docs/reproducibility.md`.

Large raw archives (W5 and W9 receipts, the 2.3 GB W4-reproduction archive) are hosted externally with checksums (`docs/external_data.md`). `verify_all.py --external <folder>` adds the receipt-level checks; an archive is accepted only if its checksum and every member match the record.

## Repository structure

| Path | Content |
|---|---|
| `simulator/` | One simulator framework: shared modules, the three engine versions used by the experiments, how each was derived, and the campaign runners (`docs/simulator.md`) |
| `experiments/` | Frozen configuration of each campaign: protocols, designs, workload bindings, releases, approvals, completion records; the W4 historical configuration and the W4 reproduction designation |
| `data/` | Road networks and demand hotspots; endpoint tables (W5, T1D, W9, W4); 1,536 T1D receipts; extracted diagnostics; historical execution ledger; derived external data |
| `results/` | Frozen analysis outputs per experiment; energy screens; external context; `results/tables/`; `results/figures/` |
| `analysis/` | Frozen analysis code per experiment; external and energy-screen analyses; figure scripts; `make_tables.py` |
| `verification/` | `verify_all.py`, negative controls, external-data fetcher |
| `provenance/` | Origin, hash and licence of every file; original checksum manifests and their coverage; external file register; ledger reconciliation; build scripts |
| `docs/` | Study design and statistics, simulator, data dictionary, reproducibility, external data, provenance and limitations |
| `environment/` | Requirements for verification; frozen simulator runtime |

## Data and code availability

The large archives listed in `docs/external_data.md` will be deposited on Zenodo; the record's DOI is added at release.

Map data © OpenStreetMap contributors, available under the Open Database License. The ESOGU-ML5EV dataset (https://doi.org/10.5281/zenodo.14912892) and the RealLabHH emoin records (https://doi.org/10.5281/zenodo.14831830) are third-party data used under their own terms and are not redistributed here.

## Contact

Saraban Salsabila (GitHub: SaraSsabila-19).
