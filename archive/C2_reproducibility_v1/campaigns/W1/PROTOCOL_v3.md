# W1 energy-model sensitivity — final implementation candidate v3

Status: candidate for independent review, not approved for launch. Preserves all completed protocols and results. The VM preparation produces the concrete protocol JSON with hashes, seeds, job order, references, environment and fingerprints. Give its exact SHA256 and real VM test log to Claude before launch. No outcomes generated at candidate preparation or unit testing.

## Question

Does the fixed-layout balanced-port service benefit at A's sites persist with a documented autonomy-load perturbation and reduced effective charging power? Separate prospective sensitivity, not physical calibration, selection-algorithm superiority or a replacement for original primary results. Original primary worst-mean B−A −0.03515625, bounds [−0.37188139401952713, 0.30156889401952713] remain inconclusive. Earlier stress B−A −0.7005208333, ordinary 95% CI [−0.9261907197, −0.4748509469] and same-site port effect −0.8680555556, adjusted CI [−1.0215997462, −0.7145113649], kept distinct. No reoptimization.

## Models and conditions

| Model | Driving/dwell W | Parked W | Effective DC bus W | Bulk battery input W | Bulk stored Wh/h |
|---|---:|---:|---:|---:|---:|
| E0 | 50 | 50 | 1500 | 1450 | 1232.5 |
| E1 | 292.8 | 50 | 1500 | 1450 | 1232.5 |
| E2 | 50 | 50 | 1130 | 1080 | 918 |
| E3 | 292.8 | 50 | 1130 | 1080 | 918 |

See SOURCE_DECISION.md for source evaluation and decision before examining outcomes. Increment 242.8 W applies to all moving legs and modeled boarding/alighting dwell, not dispatch waiting, parked, plugged or shutdown. Existing 50 W idle held constant. C1 is reduced-effective-power sensitivity, not calibrated charger rating. Original source bytes unchanged. Before initialize/cache construction set only UGV_DRIVING_AUX_POWER_W, DWELL_AUX_POWER_W and CHARGER_DC_POWER_W; E0 uses original settings unchanged. Explicit settings verification before receipt and during acceptance. Original 80% taper, terminal fraction 0.10, storage/grid efficiencies .85/.90, 9000 Wh capacity, 1800 Wh hard reserve, 50 Wh restart margin, 80/95% plug/release, stack_on, traction efficiency and other policies unchanged. E0/E1 and E2/E3 plugged rates equal at equal SOC, by construction. No intrinsic plugged-rate interaction; service effects can interact through trajectories. Grid Wh=(50×plugged hours+stored Wh/0.85)/0.90. Unplugged uses 50 W with original hard-floor shed rule. No claim of high-SOC exposure from truncated snapshots. Old simulator hash alone is not model provenance.

Layouts: A P02/P08/P16 1/2/3; A_balanced same sites 2/2/2; B P03/P08/P16 2/2/2; B_unequal same B sites 1/2/3; exactly four vehicles start at each depot, six ports, 12 vehicles. Nominal/academic/hostel; greedy and Hungarian, equally weighted. 25% initial SOC; 1800 s original request arrival window, 14400 s maximum horizon, original termination. 150 requests all four energy models, 100 requests E0/E3 only. D2 omitted. 64 matched fresh seed indices using preapproved V2 namespace and derivation exactly as prior candidate, proven disjoint from prior reserved seeds before preparation. Within count/scenario/seed demand hashes must agree across all layouts/models/policies. Different request counts not required to have identical workloads. No treating individual policies as independent seeds.

## Execution schedule and protection

48 historical E0 replays through the actual W1 worker: 24 at 150 from stress factorial extension index 0, 24 at 100 from site-port ablation index 0 (12 verified historical A/B replays and 12 new ablation-layout runs). Map A_sites_balanced→A_balanced and B_sites_unequal→B_unequal. Reuse each parent's full seed pool to preserve index/streams. Distinct replay pools by condition. Historical protocol, receipt and archive fingerprints; match canonical request hash, seed, scenario, layout, dispatch, completed/unserved, wait, queue, shutdown/recovery/end, parked shed, duration, shutdown time, total distance/withdrawal/charge and minimum SOC to historical tolerances (1e-5 absolute and 1e-9 relative). All replay outcomes excluded. No old runner launches or reconstructed prior directories.

9,216 fresh = 64×(4 models×4 layouts×3 patterns×2 policies + 2 models×4 layouts×3 patterns×2 policies). Total 9,264. First 48 replay only, then 144 first fresh complete seed, then remaining 9,072 fresh. First-block resource/integrity check only, never inspect comparative results before completing schedule. Conservative storage projection 1.25× observed raw bytes/job plus 5 GiB free reserve (individual worker also checks reserve). Historical rate ~16.85 s/job → 43.36 h estimate. No automatic retry of interrupted job; orphan log/raw output, mismatched receipt, lock busy, disk shortage or validation failure halt. Preserve evidence; audit before resuming. Preparation/launch lock completed-campaign locks read-only; independent W1 execution/worker locks. Verify all parent fingerprints at batch start and end; worker verifies local input/plan hash and approval. No second campaign. No deleting archives, receipts or older data. One worker per job with new import, exact source copies. All accepted archives and model metadata hashed before receipt. Only complete inactive campaign enters analysis. Absolute path bound to dedicated revisions/w1_energy_sensitivity_v1. No rerun based on outcomes.

## Inference

For n∈{100,150}, y_i(E,d,n) = equal average of 100×unserved/n across three scenarios and two policies for seed i. dA=y(A_balanced)−y(A); dB=y(B)−y(B_unequal); b=y(B)−y(A). Negative differences favor first-listed layout. Paired seed contrast then mean, SD, SE and t intervals (df63), same 64 seeds, no seedwise scenario maxima, no pooling of policy or scenario runs as independent. Separate families; all 28 reported irrespective of outcomes. No equivalence interpretation or across-family 95% claim.

1. Primary 1: dA(E3,150), ordinary 95%; upper <0 retained direction, lower >0 reversal, otherwise inconclusive. 0.5 per 100 descriptive only, not a validated equivalence margin.
2. Energy sensitivity 7 at 150: dA(E0), dA(E1), dA(E2), dA(E3)−dA(E0), dA(E1)−dA(E0), dA(E2)−dA(E0), dA(E3)−dA(E1)−dA(E2)+dA(E0).
3. Site/total 6 at 150: dB(E0), dB(E3), dB(E3)−dB(E0), b(E0), b(E3), b(E3)−b(E0).
4. Operational 8 at 150: dA(E0,E1,E2,E3), separately each for queue vehicle-seconds per 100 and shutdown fleet-time percent.
5. Operating point 6: dA(E0,100), dA(E3,100), dA(E3,100)−dA(E0,100), dA(E0,150)−dA(E0,100), dA(E3,150)−dA(E3,100), difference of last two. Bonferroni 0.05/m within each family. Descriptive sparse-outcome supplement for all six operating-point contrasts: negative/zero/positive paired seed counts (absolute tolerance 1e-12); 10,000 matched-seed percentile bootstrap resamples (PCG64 20261122, common resample indices, 2.5/97.5 percentiles). These are descriptive, not additional significance tests or replacements for t intervals.

Previous dA SD .76584, ordinary 95% half-width ~.191 at 64 and .383 if doubled; adjusted 7-family half-width ~.53 if doubled. New model contrast SD unknown; no guaranteed detection or power; no outcome-based adjustment. Report every cell's absolute unserved/100, unserved, completed, waiting, queue, shutdown events/time/terminal %, shed, total/productive distance, battery withdrawal/charge/grid, minimum SOC; seed means and scenario/policy means. If all observed charging below taper, note observed-only inference and sampling limitation; do not claim full coverage or recalibrate if E3 saturates. All other contrasts descriptive. No causal mediation from correlations.

## Gates

Local tests exercise actual archived _predict/advance/_withdraw methods via extracted source, synthetic no-travel pickup/dropoff geometry, split dwell; verify actual withdrawal and logs against the planning estimate. VM test repeats with full imported module and performs pure energy and analysis tests, not demand simulation. Tests do not claim full fleet parity until historical replays pass. Approval gate requires exact candidate protocol SHA256 and VM test receipt. The user will seek Claude's explicit review before using it. After 48 replays and first complete fresh block, audit progress/resources before full execution. Final analysis refuses incomplete data, unreceipted raw runs and any wrong hashes. No original study mutations.
