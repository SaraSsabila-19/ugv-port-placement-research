# R18.8 — W4 candidate input baseline / integration preparation

**REVIEW ONLY.** No remapping approval, no runtime activation, no protocol freeze, no simulation approval. A separate candidate input baseline is provided; do not replace UM originals or patch the historical W2 simulator. The R18.7 transform is preserved byte-for-byte and recomputed against source CSVs using 100-digit Decimal arithmetic. Three scenario files and 12 scenario × cell profiles are versioned. The three roles (low/middle/high) are UM:P05 / UM:P02 / UM:P01; this is the R18.7 prospective static scoring result, not an empirical optimum. The original source graph and registry are read from the existing staging root, not copied to historical directories. The profile files cannot launch a run. No seeds, sample size or new replay procedure are frozen.

## Ubuntu verification (read-only except a small report in Downloads)
Extract this ZIP under Downloads, not into the existing project. Use the existing research Python environment. Do not install software or run simulations at this step. The `requirements.txt` records the *offline review* environment, not a replacement for the W2 environment. If imports fail, stop and send the error. On Ubuntu:

```bash
cd ~/Downloads/R18_8_W4_input_baseline_v1
project="$HOME/ugv-depot-hotspot-q1"
out="$HOME/Downloads/R18_8_VM_$(date -u +%Y%m%dT%H%M%S)_$$.json"
"$HOME/ugv-battery-venv/bin/python" -B verify_baseline.py \
  --source-root "$project/revisions/w4_network_input_staging_v1" \
  --w2-root "$project/revisions/w2_vehicle_placement_v1" \
  --w2-layout campaign --output "$out"
```

Upload the report and terminal output. A passing report still states `STATIC_CHECKS_PASS_REVIEW_ONLY`; if there is no report or a traceback, stop and preserve the output. No simulation, app import, network request, historical file mutation or change to the UM graph occurs. Output path must not already exist and must be outside package/source folders. Do not execute `network_config.py`, `directed_adapter.py` or `remap_review.py` directly as part of this step: they are archived helper modules with their earlier review contexts. The R18.7 methodology is retained in METHODOLOGY.md. The earlier UTP/UM review profiles are retained for provenance only (evidence/R17_legacy_profiles.json).

## Offline reproduction
Use extracted `UGV_W4_Network_Inputs_v1.zip` staging folder, and W2 folder from `claude_review_bundle_20261127.zip`, with `--w2-layout archive`. Original archives are supplied separately. Use a new output location. `python -B test_guards.py` checks eight positive/negative cases. `verify_baseline.py` checks manifest, eight source fingerprints and three W2 archive fingerprints, all profile identities, full lineage, exact candidate transformation, route and graph equivalence after integer conversion, all three demand scenarios, and the prospective depot ranking. It audits geometry endpoint alignment and relative length discrepancy; no physics test. Campaign mode additionally checks seven app/allocator file copies against the frozen identities. The report records versions; different versions are not automatically certified as runtime-equivalent. Source checks use exceptions rather than assert. The checksum manifest covers the delivered files but is not a signature.

## Remaining gates and constraints
1. Explicit approval of remapping as a **modelled** pickup proxy, and selected role mapping. Keep original input version permanently. Original 100 m eligibility inferred, not recovered source code; actual safe/allowed pickup access is unverified. 50 m geometry threshold borderline for one feature. Scenario weight totals exactly preserved but academic TV and row-based draws change. Do not claim identical demand realization across campuses.
2. Live fingerprint/environment checks; integrated isolated W2 runtime with explicit UM paths and scoped receipts, authoritative depot registry, directed edge selection, cache, motion/energy and workload checks. Prior candidate patch still deliberately blocks UM; this package does not implement app wiring. Historical UTP mode needs all 12 authorised legacy reference replays, not claimed by static tests. No silent resampling or symmetric paths.
3. Resolve disk capacity (last reported 4.4 GB available, below 5 GiB reserve). No deletion of evidence. Measure actual planned output needs, arrange additional space or approved separate volume before any replay/pilot.
4. Prospective W4 design and seed isolation; new protocol freeze, independent review and explicit execution approval. W4 changes network and routing semantics, not an isolated network-only effect. No outcome-based site selection or pilot tuning. No simulation in this package.

OSM-derived data © OpenStreetMap contributors, ODbL; release/licensing approval pending. No physical road validation or passenger access certification implied.
