# R23 — Manuscript tables (review draft)
Full precision in CSV. Main and supplementary numbering provisional.

## Table01_parameters
W2/W4 shared operating point (E0), and W1 energy sensitivity inputs. Not field calibrated; see source provenance.

| Parameter | Value | Source_or_scope |
| --- | --- | --- |
| Vehicles | 12 | Fixed W2/W4 design |
| Charging ports / depots | 6 / 3 | Fixed budget |
| Fleet placements | 4/4/4; 2/4/6 | Low / middle / high depot roles |
| Port allocations | 1/2/3; 2/2/2 | Fixed vectors |
| Demand | 150 in 1800 s | Proxy scenarios; W1 also 100 |
| Pickup deadline | 480 s | Maximum pickup wait |
| Episode cap | 14400 s | Termination also by completion/settling |
| Dispatch | Greedy; Hungarian | Fixed conditions, equal weights |
| Initial SOC / reserve | 25% / 20% | 450 Wh initially above reserve |
| Battery capacity | 9000 Wh | Model assumption |
| Speed cap / motion step | 22 km/h / 0.30 s | Model assumption |
| Boarding dwell | 10 s | Model assumption |
| E0 travel/dwell and parked auxiliary | 50 W / 50 W | Model assumption |
| E1/E3 active auxiliary | 292.8 W | 50 W + Brown et al. (2022) 242.8 W analogue |
| E0/E1 charger DC bus | 1500 W | Model assumption |
| E2/E3 charger DC bus | 1130 W | Rentech datasheet analogue |
| Charger / battery charge efficiency | 0.90 / 0.85 | Model assumption |
| Charge taper onset / end fraction | 0.80 SOC / 0.10 | Model assumption |
| Low-energy restart margin | 50 Wh | Model assumption |

## Table02_campaign_inventory
Fresh inferential runs are separate from 84 original replay receipts, 96 W4 pilot jobs, technical fixtures and 24 later numerical verification replays. Across-campaign counts do not represent one inferential sample.

| campaign | network | fresh_inferential | pilot | original_replay | seed_blocks |
| --- | --- | --- | --- | --- | --- |
| W1 | UTP | 9216 | 0 | 48 | 64 |
| W2 | UTP | 3072 | 0 | 12 | 128 |
| W3 | UTP | 3072 | 0 | 12 | 128 |
| Stress | UTP | 3840 | 0 | 12 | 128 |
| W4 | UM | 3072 | 96 | 0 | 128 |

## Table03_main_contrasts
Frozen paired-t effects in unserved requests per 100; episode conversion multiplies by 1.5. Interaction is a difference of balancing effects, not savings. Separate 95% primary and adjusted secondary families.

| network | contrast | n | estimate | lower | upper | CI_pct | requests_per_150_episode | episode_CI_lower | episode_CI_upper | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UTP | equal_fleet | 128 | -0.76476 | -0.92094 | -0.60857 | 98.75 | -1.1471 | -1.3814 | -0.91285 | frozen |
| UTP | unequal_fleet | 128 | 0.47569 | 0.32003 | 0.63136 | 98.75 | 0.71354 | 0.48004 | 0.94704 | frozen |
| UTP | interaction | 128 | 1.2405 | 1.0907 | 1.3902 | 95 | 1.8607 | 1.6361 | 2.0853 | frozen |
| UM | equal_fleet | 128 | -0.5816 | -0.72679 | -0.43641 | 97.5 | -0.8724 | -1.0902 | -0.65461 | frozen |
| UM | unequal_fleet | 128 | 0.44271 | 0.31769 | 0.56773 | 97.5 | 0.66406 | 0.47653 | 0.85159 | frozen |
| UM | interaction | 128 | 1.0243 | 0.87478 | 1.1738 | 95 | 1.5365 | 1.3122 | 1.7607 | frozen |

## Table04_supporting_frozen_results
Selected supporting contrasts from the original frozen families. W1 dA denotes balanced minus uneven ports at the tested equal fleet; E0–E3 energy definitions in Table I. W3 primary is the port-by-policy interaction, not the direct policy difference. No equivalence claim. Stress equal-fleet contrast is not the stress primary B−A.

| campaign | contrast | n_seeds | estimate | lower | upper | CI_pct | unit | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W1 | dA(E3,150) | 64 | -1.1042 | -1.3151 | -0.89326 | 95 | unserved per 100 | frozen |
| W1 | dA(E0,150) | 64 | -0.67188 | -1.0069 | -0.33684 | 99.286 | unserved per 100 | frozen |
| W1 | dA(E1,150) | 64 | -1.224 | -1.575 | -0.8729 | 99.286 | unserved per 100 | frozen |
| W1 | dA(E2,150) | 64 | -0.71181 | -1.0121 | -0.41148 | 99.286 | unserved per 100 | frozen |
| W1 | dA(E0,100) | 64 | -0.020833 | -0.10513 | 0.063466 | 99.167 | unserved per 100 | frozen |
| W1 | dA(E3,100) | 64 | -0.70573 | -1.0406 | -0.37085 | 99.167 | unserved per 100 | frozen |
| Stress | A_balanced-A | 128 | -0.86806 | -1.0216 | -0.71451 | 97.5 | unserved per 100 | frozen |
| W3 | port_at_FIFO | 128 | -0.58594 | -0.75742 | -0.41445 | 98.75 | unserved per 100 | frozen |
| W3 | port_at_low_SOC | 128 | -0.59635 | -0.76682 | -0.42589 | 98.75 | unserved per 100 | frozen |
| W3 | port × charging priority interaction | 128 | -0.010417 | -0.030295 | 0.0094616 | 95 | unserved per 100 | frozen |
| W3 | policy_at_unequal_ports | 128 | 0.015625 | -0.0027791 | 0.034029 | 98.75 | unserved per 100 | frozen |
| W3 | policy_at_balanced_ports | 128 | 0.0052083 | -0.013491 | 0.023908 | 98.75 | unserved per 100 | frozen |

## Table05_operating_metrics
Descriptive episode metrics. Pooled throughput is total completions / total elapsed fleet-hours; mean episode throughput is the mean of episode-specific ratios. Neither is steady state or directly comparable to the arrival-window release rate.

| network | jobs | requests | completed | unserved | unserved_pct | mean_completed_per_episode | mean_completed_per_vehicle | mean_duration_min | pooled_completions_per_fleet_hour | mean_episode_completions_per_fleet_hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UTP | 3072 | 460800 | 381233 | 79567 | 17.267 | 124.1 | 10.342 | 43.817 | 169.93 | 170.26 |
| UM | 3072 | 460800 | 232160 | 228640 | 49.618 | 75.573 | 6.2977 | 42.729 | 106.12 | 106.41 |

## TableS01_cell_means
Four tested layouts only; lowest observed mean is aligned in both networks, not a global optimum.

| network | cell | mean_unserved_per_100 | unserved_requests | request_instances |
| --- | --- | --- | --- | --- |
| UTP | A | 17.996 | 20731 | 115200 |
| UTP | A_balanced | 17.231 | 19850 | 115200 |
| UTP | A_balanced_unequal_fleet | 17.159 | 19767 | 115200 |
| UTP | A_proportional | 16.683 | 19219 | 115200 |
| UM | A | 50.115 | 57733 | 115200 |
| UM | A_balanced | 49.534 | 57063 | 115200 |
| UM | A_balanced_unequal_fleet | 49.633 | 57177 | 115200 |
| UM | A_proportional | 49.19 | 56667 | 115200 |

## TableS02_arrival_cohorts
Retrospective descriptive counts and rates; denominator is requests within the respective arrival cohort across repeated matched layouts.

| network | arrival_cohort | requests | unserved | unserved_pct | unserved_per_episode |
| --- | --- | --- | --- | --- | --- |
| UTP | 0-10min | 156816 | 0 | 0 | 0 |
| UTP | 10-20min | 151248 | 10447 | 6.9072 | 3.4007 |
| UTP | 20-30min | 152736 | 69120 | 45.255 | 22.5 |
| UM | 0-10min | 153936 | 8229 | 5.3457 | 2.6787 |
| UM | 10-20min | 155256 | 95781 | 61.692 | 31.179 |
| UM | 20-30min | 151608 | 124630 | 82.205 | 40.57 |

## TableS03_depot_coverage
Static depot-to-pickup reference (480 s) under each runtime routing representation; node, proxy weight and realized-instance coverage are distinct. Not dynamic service feasibility.

| network | scenario | role | covered_nodes | positive_nodes | weight_pct | actual_pct | max_pickup_s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UTP | nominal | P02 | 73 | 73 | 100 | 100 | 402.01 |
| UTP | nominal | P08 | 73 | 73 | 100 | 100 | 379.37 |
| UTP | nominal | P16 | 73 | 73 | 100 | 100 | 292.38 |
| UTP | academic | P02 | 73 | 73 | 100 | 100 | 402.01 |
| UTP | academic | P08 | 73 | 73 | 100 | 100 | 379.37 |
| UTP | academic | P16 | 73 | 73 | 100 | 100 | 292.38 |
| UTP | hostel | P02 | 73 | 73 | 100 | 100 | 402.01 |
| UTP | hostel | P08 | 73 | 73 | 100 | 100 | 379.37 |
| UTP | hostel | P16 | 73 | 73 | 100 | 100 | 292.38 |
| UM | nominal | UM:P05 | 146 | 179 | 79.896 | 79.63 | 563.59 |
| UM | nominal | UM:P02 | 150 | 179 | 78.456 | 78.396 | 611.42 |
| UM | nominal | UM:P01 | 179 | 179 | 100 | 100 | 442.72 |
| UM | academic | UM:P05 | 146 | 179 | 79.405 | 78.99 | 563.59 |
| UM | academic | UM:P02 | 150 | 179 | 80.381 | 80.417 | 611.42 |
| UM | academic | UM:P01 | 179 | 179 | 100 | 100 | 442.72 |
| UM | hostel | UM:P05 | 146 | 179 | 79.162 | 79.286 | 563.59 |
| UM | hostel | UM:P02 | 150 | 179 | 73.371 | 72.969 | 611.42 |
| UM | hostel | UM:P01 | 179 | 179 | 100 | 100 | 442.72 |

## TableS04_shutdown
UTP operational family of six; UM retrospective nominal 95% intervals. The UM equal-fleet interval includes zero. No study-wide multiplicity guarantee.

| campaign | contrast | n_seeds | estimate | lower | upper | CI_pct | unit | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W2 (UTP) | port_at_equal_fleet | 128 | 0.48578 | 0.33235 | 0.63922 | 99.167 | percentage points | frozen |
| W2 (UTP) | port_at_unequal_fleet | 128 | 0.54801 | 0.40649 | 0.68953 | 99.167 | percentage points | frozen |
| W2 (UTP) | interaction | 128 | 0.062229 | -0.13914 | 0.2636 | 99.167 | percentage points | frozen |
| W4 (UM) | port_at_equal_fleet | 128 | 0.094227 | -0.075309 | 0.26376 | 95 | percentage points | exploratory nominal |
| W4 (UM) | port_at_unequal_fleet | 128 | 0.24212 | 0.075344 | 0.40889 | 95 | percentage points | exploratory nominal |
| W4 (UM) | interaction | 128 | 0.14789 | -0.061844 | 0.35762 | 95 | percentage points | exploratory nominal |

## TableS05_robustness
Exploratory M8 bootstrap (20,000 draws), sign-flip (20,000, plus-one correction) and Wilcoxon. Fixed RNG 20261207; sign tolerance 1e-12. Frozen paired-t results remain primary; tests rely on their assumptions.

| network | contrast | level | n | mean | t_lower | t_upper | boot_lower | boot_upper | signflip_p | wilcoxon_p | positive | negative | zero |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UTP | equal_fleet | 0.9875 | 128 | -0.76476 | -0.92094 | -0.60857 | -0.91667 | -0.61198 | 4.9998e-05 | 1.7124e-17 | 16 | 106 | 6 |
| UTP | unequal_fleet | 0.9875 | 128 | 0.47569 | 0.32003 | 0.63136 | 0.32205 | 0.62414 | 4.9998e-05 | 4.8809e-11 | 94 | 22 | 12 |
| UTP | interaction | 0.95 | 128 | 1.2405 | 1.0907 | 1.3902 | 1.0911 | 1.3889 | 4.9998e-05 | 4.5407e-21 | 119 | 6 | 3 |
| UM | equal_fleet | 0.975 | 128 | -0.5816 | -0.72679 | -0.43641 | -0.72656 | -0.4375 | 4.9998e-05 | 5.8062e-13 | 21 | 100 | 7 |
| UM | unequal_fleet | 0.975 | 128 | 0.44271 | 0.31769 | 0.56773 | 0.32031 | 0.56684 | 4.9998e-05 | 4.9316e-11 | 91 | 29 | 8 |
| UM | interaction | 0.95 | 128 | 1.0243 | 0.87478 | 1.1738 | 0.87758 | 1.1727 | 4.9998e-05 | 8.4139e-20 | 114 | 10 | 4 |

## TableS06_strata
Descriptive results by fixed scenario and dispatcher; not separately tested hypotheses.

| network | scenario | algorithm | A | A_balanced | A_balanced_unequal_fleet | A_proportional | equal_fleet | unequal_fleet | interaction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UTP | nominal | greedy | 20.151 | 19.099 | 19.224 | 18.99 | -1.0521 | 0.23438 | 1.2865 |
| UTP | nominal | hungarian | 21.083 | 20.562 | 20.641 | 20.25 | -0.52083 | 0.39062 | 0.91146 |
| UTP | academic | greedy | 15.484 | 14.729 | 14.339 | 13.849 | -0.75521 | 0.48958 | 1.2448 |
| UTP | academic | hungarian | 16.875 | 16.151 | 15.578 | 15.172 | -0.72396 | 0.40625 | 1.1302 |
| UTP | hostel | greedy | 16.672 | 15.734 | 15.885 | 15.188 | -0.9375 | 0.69792 | 1.6354 |
| UTP | hostel | hungarian | 17.708 | 17.109 | 17.286 | 16.651 | -0.59896 | 0.63542 | 1.2344 |
| UM | nominal | greedy | 49.812 | 49.188 | 49.365 | 49.031 | -0.625 | 0.33333 | 0.95833 |
| UM | nominal | hungarian | 50.161 | 49.688 | 49.552 | 49.141 | -0.47396 | 0.41146 | 0.88542 |
| UM | academic | greedy | 49.823 | 49.036 | 49.109 | 48.776 | -0.78646 | 0.33333 | 1.1198 |
| UM | academic | hungarian | 50.307 | 49.682 | 49.469 | 49.13 | -0.625 | 0.33854 | 0.96354 |
| UM | hostel | greedy | 50.276 | 49.745 | 50.005 | 49.385 | -0.53125 | 0.61979 | 1.151 |
| UM | hostel | hungarian | 50.312 | 49.865 | 50.297 | 49.677 | -0.44792 | 0.61979 | 1.0677 |
