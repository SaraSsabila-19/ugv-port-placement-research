# R18.9 — approved isolated integration boundary, v1

Status: ISOLATED_BOUNDARY_PASS_RUNTIME_BLOCKED (offline). The user approved remapping and depot-role mapping and isolated integration on 4 December 2026; exact wording is in APPROVAL.json, bound to the original R18.8 baseline and live report hashes. This records the approval in a new version without editing the review-only R18.8 files. It does not enable simulations, full app startup, legacy replay, or grant physical access certification.

The executable checker loads only ten selected frozen W2 functions into a separate in-memory namespace; no full simulator import, web server, vehicle engine, scheduling loop or campaign runner. It uses the verified directed graph, remapped demand, authoritative eligible station registry, and unchanged frozen charging allocator. Two adaptations are confined to the extracted functions: deterministic minimum-length parallel edge tie-break by key type/string, and failure rather than silent resampling of unreachable OD. Legacy source remains untouched. The tests include twelve home/port profiles, one synthetic allocator snapshot per profile, eight fixture OD pairs per profile (arbitrary unit-test seed 101, not a campaign seed), selected route comparison, and geometry endpoints/midpoints. Negative checks test cache replacement, directed reachability and parallel ties. This is boundary integration, not full runtime integration; catalog here is deliberately a minimal candidate catalog, not a completed single-depot reference ranking. No receipt is a simulated result.

## Ubuntu check (new unique scratch folder; do not install packages)
Download this ZIP to ~/Downloads, then run the following as one block:

```bash
(
set -e
set -o pipefail
cd ~/Downloads
project="$HOME/ugv-depot-hotspot-q1"
py="$project/.venv-depot/bin/python"
work=$(mktemp -d "$HOME/Downloads/R18_9_check_XXXXXX")
unzip -q R18_9_Isolated_Integration_v1_REVIEW.zip -d "$work"
cd "$work/R18_9_isolated_integration_v1"
sha256sum -c SHA256SUMS.txt
out="$HOME/Downloads/R18_9_VM_$(date -u +%Y%m%dT%H%M%S)_$$.json"
"$py" -B check_integration.py \
  --source-root "$project/revisions/w4_network_input_staging_v1" \
  --w2-root "$project/revisions/w2_vehicle_placement_v1" \
  --w2-layout campaign --output "$out"
ls -lh "$out"
df -h "$HOME"
)
```
Expected `ISOLATED_BOUNDARY_PASS_RUNTIME_BLOCKED`, Profiles: 12 | Directional routes: 3222. Send report and terminal output. If any assertion/check/import fails, stop; do not repair historical files. The check repeats R18.8 verification and compares eight invariant fields with the live report. Requires pandas in addition to existing NetworkX, Shapely, PyProj. Uses only small scratch outputs, not campaign storage. No backups or deletion required.

## Remaining gates
Full app wiring (directed graph load, exact input provenance, authoritative registry, directional benchmark scores, explicit profile setup, route selection and runtime launch safeguards); dynamic motion/energy/dispatch/station selection; new network-scoped run settings and receipts; pinned-environment legacy replay parity; storage capacity; frozen protocol and separately approved experimental runs. Offline package cannot validate VM runtime behavior. Original demand-generation code remains unrecovered; physical pickup suitability unverified. W4 would change both network and routing semantics. Do not claim a network-only effect. The original baseline remains immutable. OSM-derived data © OpenStreetMap contributors; licensing review remains pending.
