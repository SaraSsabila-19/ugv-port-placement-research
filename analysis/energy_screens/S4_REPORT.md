# W8 Stage 4 — full-campaign fixed-motion energy sensitivity

## Decision and scope
Completed a revised exploratory open-loop assessment, not a closed-loop energy robustness experiment. The original plan's full physical-parameter motion recalculation for every draw, actual chemistry-specific charge curves, exact recovery trajectories and independent external validation are not achieved. The implementation supplement was fixed before numerical evaluation; external W6 results were already known. No new fleet simulations, no frozen-file changes. The scenario ranges are not physical confidence intervals or an exhaustive plausible envelope. Author approval of the deviation remains required.

## Verification
All nine export hashes match; the extraction-report hash matches the Stage 2 return. All 7,248 run identities, parameter bindings and network/stage/SOC labels match the frozen endpoints. One nominal parameter set, 86,976 vehicle episodes, 1,650,969 completed legs, 65,687 types. Independent isolated engine reconstruction and sparse aggregation reproduce per-vehicle recorded driving energy to 1.024e-12 Wh, duration to 3.64e-12 s and distance to 5.46e-12 m; counts exactly. Pack balance residual <=1.92e-9 Wh. Nominal phase energy reproduction <=1.36e-11 Wh. These are numerical, not physical accuracy checks.

## Method
Positive-force phase work is recomputed from the nominal phase start speed, distance, acceleration and inferred occupancy. Across the assumed parameter box the sign of each phase force remains invariant. Sufficient statistics permit exact fixed-motion work recalculation with changed mass, rolling resistance, drag, efficiency and driving auxiliaries, including an 800 W HVAC scenario. Non-driving withdrawal is held fixed. The upper mass/rolling/drag corner requires force or wheel power above the nominal motor limits over 8.82% of frequency-weighted distance on these fixed phases; therefore this is a stress calculation, not necessarily executable motion. A deterministic distance/mass-stratified sample of 896 positive-distance leg types was independently rerun using the isolated engine with adjusted parameters at two representative joint W5CD 50% SOC median and p90 withdrawal draws: 1,792/1,792 calculations completed; 95th-percentile absolute fixed-motion relative energy differences 0.0021% and 0.2814%, maximum 8.23% and 15.66%, respectively. This does not establish agreement across all draws.

Ten independent uniform scenario inputs; HVAC off/full analysed separately. Grouping by network, stage and initial SOC; report means over all vehicle episodes in each group, not independent vehicle inference. Scrambled Sobol A/B 4096 and 16384 base draws; 12 evaluations per base row; Jansen total indices, first-order estimates, 256 paired-row bootstrap replicates (numerical stability diagnostic, not physical confidence interval). At 16384, all 800 total-index interval widths <=0.03297; maximum total-index change from 4096 <=0.00176. Capacity/charger parameters affect headroom/recovery, not recorded driving. Replenishment time for total withdrawal at continuous full bulk power is an ideal lower bound, not actual recharge time or full-cycle electricity. No taper, queue, access travel or schedule change is modelled. Individual H = initial usable energy above reserve / counterfactual cumulative pack withdrawal; H infinite for zero withdrawal (retained); group H = initial usable energy / mean withdrawal. No-charge headroom is not a reserve-violation metric when charging replenishes energy.

## Main results (Experiment 2, 6048 vehicle episodes per network/SOC)

| HVAC | Network | SOC | Nominal mean Wh | Scenario p90 mean Wh | H nominal | H p90, nominal capacity | H p90, 65% capacity |
|---|---|---:|---:|---:|---:|---:|---:|
| off | UTP | 25% | 509.71 | 1316.08 | 0.883 | 0.342 | 0.222 |
| off | UM | 25% | 520.77 | 1418.95 | 0.864 | 0.317 | 0.206 |
| off | UTP | 50% | 591.07 | 1526.30 | 4.568 | 1.769 | 1.150 |
| off | UM | 50% | 756.24 | 2063.85 | 3.570 | 1.308 | 0.850 |
| full | UTP | 25% | 509.71 | 1662.04 | 0.883 | 0.271 | 0.176 |
| full | UM | 25% | 520.77 | 1796.71 | 0.864 | 0.250 | 0.163 |
| full | UTP | 50% | 591.07 | 1920.38 | 4.568 | 1.406 | 0.914 |
| full | UM | 50% | 756.24 | 2594.49 | 3.570 | 1.041 | 0.676 |

At 25% SOC/HVAC off, Crr total-effect indices 0.909 UTP and 0.918 UM for group mean withdrawal; large sensitivity is conditional on the broad chosen Crr interval, not evidence for a measured physical ranking. Under p90 energy with nominal capacity at 50% SOC/HVAC full, 34.82% UTP and 81.28% UM of fixed vehicle histories have H<1.2. At 65% capacity these shares are 82.03% and 99.16%. No implication for actual service outcomes.

## ESOGU external compatibility
Same W6 screened winter trips (19, three recording dates), speed correction, mass assumptions, DC-link measurements. Broad assumed parameter envelope (4096 Sobol draws; flat no regeneration and separate grade/partial-regen structure) includes 19/19 measured net energies in each central 90% interval, exceeding 17/19 threshold. Median interval width is 75.4% and 77.7% of measured trip energy, respectively. Not independent: prior evaluation already examined these trips and Crr range intentionally encompasses effective fits. No widening after this run. No battery-terminal or charge validation and no claim of a calibrated target model.

## Decision triggers
T1: numerical screen exceeded (6.82% UTP source-direction exposure; 10.59% fixed-endpoint extra distance). Current physical restrictions unverified; keep UTP undirected-model claim or separately approve graph verification and directed replication. T2: conditional screen fires in UM (H 1.041 with 800 W even at nominal capacity) and both networks in reduced-capacity scenario. T3: conditional screen fires (25% group H falls 61–63% off and 69–71% full at p90, nominal capacity). T4: coverage criterion passes under broad assumptions only. T5: original exact expiry classifications unavailable; descriptive mechanism only. T6: no new seeds, retain three-pool uncertainty. Retain numerical W5 effects only as nominal-condition results, not even their sign under changed physics. No simulations authorised. If the authors choose to strengthen the paper, a prospective paired directed UTP replication and targeted energy tests require separate approval, corrected model and new protocol. Default under current approved revision: narrow claims.

## Contextual references (not target calibration)
- National Academies (2021), *Assessment of Technologies for Improving Light-Duty Vehicle Fuel Economy—2025–2035*, ch. 8: https://www.nationalacademies.org/read/26092/chapter/9
- NHTSA, 2017–2025 CAFE PRIA final (external light-duty efficiency context): https://www.nhtsa.gov/sites/nhtsa.gov/files/2017-25_cafe_pria_final.pdf
- Carlson (2012), Chevrolet Volt onboard charger testing, SAE TR-OSTI-VSR_019: https://saemobilus.sae.org/papers/advanced-vehicle-testing-activity-benchmark-testing-chevrolet-volt-onboard-charger-tr-osti-vsr_019
- Saltelli et al. (2010), variance-based sensitivity design and total index: https://doi.org/10.1016/j.cpc.2009.09.018
- W6.02 external energy assessment and archived parameter notes; physical stress ranges are assumptions. The cited contextual sources have not all been read in full.
