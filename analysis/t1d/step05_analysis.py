import os
import io
import sys
import csv
import json
import math
import gzip
import fcntl
import hashlib
import zipfile
import statistics
import subprocess
import importlib.metadata

from pathlib import Path
from collections import Counter, defaultdict
from functools import lru_cache
from datetime import datetime, timezone
from itertools import product

import numpy as np
import networkx as nx
import osmnx as ox
from scipy.special import stdtrit

ROOT = (
    Path.home()
    / "Downloads/T1D_01B_LOCAL_fticw1yg"
    / "T1D_02I_FINAL_qej5e4sr"
)

REPO = Path.home() / "ugv-depot-hotspot-q1"
OUT = Path(__file__).resolve().parent

CAMPAIGN = ROOT / "campaign"
RELEASE = ROOT / "T1D_RELEASE_CANDIDATE.json"
CONTROLLER = ROOT / "t1d_controller.py"
TECH = CAMPAIGN / "TECHNICAL_COMPLETE.json"
PROD = CAMPAIGN / "PRODUCTION_COMPLETE.json"
FINAL = CAMPAIGN / "STEP_04_FINAL_ACCEPTANCE.json"
ENDPOINTS = CAMPAIGN / "endpoints.csv"
RECEIPTS = CAMPAIGN / "analysis_receipts"

AMENDMENT = ROOT / "T1D_RECOVERY_AMENDMENT_v0.2.2.json"
MANIFEST = ROOT / "INTERRUPTED_CAMPAIGN_SHA256.json"

PRESERVED = (
    ROOT / "campaign_INTERRUPTED_20261212_bdd64520"
)

PACKAGE = Path.home() / "Downloads/W8_STAGE8_2_T1D_v02.zip"

RELEASE_HASH = (
    "20aa73409df4577b5b3e85d710b2d9b62035ae17ef8ae5e1bdde07b242c7eef7"
)

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    return json.loads(Path(path).read_text())

def verify(path, expected):
    path = Path(path)

    need(
        path.is_file() and not path.is_symlink(),
        "Missing or unsafe file: " + str(path)
    )

    need(
        sha(path) == expected,
        "Fingerprint mismatch: " + str(path)
    )

def write_json(path, obj):
    with Path(path).open("x") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())

def rows(path):
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))

def byte_rows(data):
    return list(csv.DictReader(
        io.StringIO(data.decode("utf-8-sig"))
    ))

def close(a, b, tol=1e-9):
    need(
        math.isfinite(a)
        and math.isfinite(b)
        and abs(a-b) <= tol,
        f"Numeric disagreement: {a} versus {b}"
    )

def tree_manifest(root):
    result = {}

    for p in sorted(root.rglob("*")):
        need(not p.is_symlink(), "Unexpected symlink")

        if p.is_file():
            result[p.relative_to(root).as_posix()] = sha(p)

    return result

def verify_archive(folder, expected_receipt):
    rp = folder / "controller_receipt.json"
    zp = folder / "archive.zip"

    need(
        folder.is_dir() and not folder.is_symlink(),
        "Invalid commit directory"
    )

    need(
        {p.name for p in folder.iterdir()}
        == {"controller_receipt.json", "archive.zip"},
        "Unexpected commit contents"
    )

    verify(rp, expected_receipt)

    rec = read(rp)

    need(
        rec["execution_id"] == folder.name
        and rec["archive_validated"] is True,
        "Receipt identity mismatch"
    )

    verify(zp, rec["archive_sha256"])

    need(
        zp.stat().st_size == rec["archive_bytes"],
        "Archive size mismatch"
    )

    return rec, zp

print("=== STEP 05: COMPLETE ANALYSIS AND INDEPENDENT AUDIT ===")
print("Output directory:", OUT)

print("\n=== AUTHENTICATING FROZEN RELEASE ===")

verify(RELEASE, RELEASE_HASH)

verify(
    CONTROLLER,
    "0ce0dfc6be20c61df7428e68c005c401cfcaf03392d49603c1c8a88dde98f51b"
)

verify(
    TECH,
    "c58f297bed7b939a7f137a17e87bffaae42049acc62e5818b1b2a5c7e1c65dad"
)

verify(
    ROOT / "FREEZE_APPROVAL.json",
    "afc60ba6d3bea239128a52005cd07016a26db03c92899aef4137142061a36fe2"
)

verify(
    ROOT / "TECHNICAL_APPROVAL.json",
    "0600cf9a2dbc394d6baa0ad7d719915360d5ee13fe89f9b7413ee97babc4aff2"
)

verify(
    ROOT / "PRODUCTION_APPROVAL.json",
    "132125560a0dad55aa7307395af29e3fa8a45ff71c6c2a6d3f6cb5842a797b40"
)

release = read(RELEASE)
tech = read(TECH)
prod = read(PROD)
final = read(FINAL)

for p, h in release["protected_input_sha256"].items():
    verify(p, h)

need(
    final["status"] == "STEP_04_COMPLETE_ANALYSIS_PENDING"
    and final["release_sha256"] == RELEASE_HASH
    and final["production_simulations"] == 1536
    and final["validated_production_receipts"] == 1536
    and final["authenticated_production_archives"] == 1536
    and final["automatic_retries"] == 0
    and final["excluded_production_jobs"] == 0
    and final["interim_analysis"] is False
    and final["statistical_analysis_performed"] is False,
    "Final acceptance incomplete"
)

verify(PROD, final["production_report_sha256"])
verify(ENDPOINTS, final["endpoints_sha256"])

need(
    prod["status"] == "PRODUCTION_COMPLETE_ANALYSIS_PENDING"
    and prod["jobs_completed"] == 1536
    and prod["release_sha256"] == RELEASE_HASH
    and prod["endpoints_sha256"] == sha(ENDPOINTS),
    "Production completion mismatch"
)

need(
    not (CAMPAIGN / "FAILED.json").exists()
    and not list((CAMPAIGN / "attempts").iterdir()),
    "Unresolved campaign failure"
)

print("Frozen release: PASS")
print("Approval chain: PASS")
print("Final acceptance record: PASS")
print("Production completion record: PASS")
print("Endpoint fingerprint: PASS")

print("\n=== VERIFYING RECOVERY AMENDMENT ===")

verify(AMENDMENT, final["recovery_amendment_sha256"])

verify(
    MANIFEST,
    final["interrupted_campaign_manifest_sha256"]
)

amendment = read(AMENDMENT)

need(
    amendment["frozen_release_sha256"] == RELEASE_HASH
    and amendment["scientific_design_changed"] is False
    and amendment[
        "interrupted_production_excluded_from_inference"
    ] is True,
    "Recovery amendment mismatch"
)

need(
    tree_manifest(PRESERVED) == read(MANIFEST),
    "Preserved interrupted campaign changed"
)

print("Recovery amendment: PASS")
print("Earlier interrupted campaign: INTACT")
print("Earlier production commits excluded: 10")
print("Replacement production campaign: COMPLETE")

print("\n=== CHECKING SOFTWARE ENVIRONMENT ===")

need(
    sys.version_info[:3] == (3, 14, 4),
    "Python version mismatch"
)

for package, expected in {
    "numpy": "2.5.4",
    "scipy": "1.18.1",
    "pandas": "3.1.1",
    "networkx": "3.7",
    "osmnx": "2.1.1"
}.items():

    actual = importlib.metadata.version(package)

    need(actual == expected, package + " version mismatch")

    print(package, actual, "PASS")

print("\n=== AUTHENTICATING ORIGINAL ANALYSIS MATERIAL ===")

verify(
    PACKAGE,
    "67021528f5ed8950cc91408f6b7a667a1df735d61f7a1f4c6f719f474f8e575f"
)

assets = {
    "T1D/t1d_analysis.py": (
        "c042f120a7647a19cec0bca083003d9fc90190edd512d4a0d0677ca5ff834657"
    ),
    "T1D/T1D_job_registry_DRAFT.csv": (
        "63ca2243ae2cf8ea8e6c6e30e7bd1c7c3ce6705e65756c5458508e3e14988ba5"
    ),
    "T1D/workloads_frozen/workload_manifest.csv": (
        "67c654cd919817585a75805728e64e7af086be14144d44a83894971ea94d1f92"
    )
}

with zipfile.ZipFile(PACKAGE) as z:

    for member, expected in assets.items():

        data = z.read(member)

        need(
            digest(data) == expected,
            "Original analysis asset mismatch"
        )

        target = OUT / Path(member).name

        with target.open("xb") as f:
            f.write(data)

        print(target.name, "PASS")

ANALYSIS = OUT / "t1d_analysis.py"
REGISTRY = OUT / "T1D_job_registry_DRAFT.csv"
WORKLOADS = OUT / "workload_manifest.csv"

contract = read(release["contract"])
plan = read(release["plan"])

bindings = {
    b["execution_id"]: b
    for b in contract["job_bindings"]
}

production_ids = plan["stages"]["confirmatory"]
production_set = set(production_ids)
technical_ids = set(bindings) - production_set

need(
    len(bindings) == 1632
    and len(production_ids) == 1536
    and len(production_set) == 1536
    and len(technical_ids) == 96,
    "Frozen registry accounting mismatch"
)

registry = {
    r["job_id"]: r
    for r in rows(REGISTRY)
    if r["phase"] == "confirmatory"
}

workloads = {
    r["workload_group"]: r
    for r in rows(WORKLOADS)
    if r["phase"] == "confirmatory"
}

need(
    set(registry) == production_set
    and len(workloads) == 96,
    "Original registry or workload mismatch"
)

endpoint_rows = rows(ENDPOINTS)

ep = {r["job_id"]: r for r in endpoint_rows}

need(
    len(endpoint_rows) == len(ep) == 1536
    and set(ep) == production_set,
    "Endpoint table coverage mismatch"
)

need(
    set(final["receipt_sha256"]) == production_set
    and set(tech["receipt_sha256"]) == technical_ids,
    "Receipt manifest coverage mismatch"
)

need(
    {p.name for p in (CAMPAIGN / "commits").iterdir()}
    == set(bindings),
    "Commit inventory mismatch"
)

need(
    {p.name for p in RECEIPTS.iterdir()}
    == {eid + ".json" for eid in production_ids},
    "Analysis receipt inventory mismatch"
)

print("Production registry: 1536/1536")
print("Technical registry: 96/96")
print("Workload manifest: 96 confirmatory groups")
print("Pilot exclusion: PASS")

print("\n=== CHECKING CONTROLLER LOCK ===")

lock_path = CAMPAIGN / "controller.lock"

need(
    lock_path.is_file() and not lock_path.is_symlink(),
    "Controller lock missing"
)

LOCK = lock_path.open("rb")
fcntl.flock(LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)

print("Controller lock: ACQUIRED")

print("\n=== VERIFYING TECHNICAL AND SEED EVIDENCE ===")

for eid, expected in tech["receipt_sha256"].items():

    verify_archive(
        CAMPAIGN / "commits" / eid,
        expected
    )

review_path = ROOT / "T1D_FINAL_RELEASE_REVIEW.json"

verify(
    review_path,
    "eed03e02e2d4c679d10f1f3c8ec6d4f74b43c4b72ce0896f8170e6c99ed660dc"
)

review = read(review_path)

need(
    review["historical_rng_runs_checked"] == 7248
    and review["historical_rng_derivations_checked"] == 28992
    and review["historical_rng_derivation_mismatches"] == 0
    and review["seed_collisions"] == 0
    and review["analysis_regression_tests_passed"] == 35,
    "Historical seed or regression evidence incomplete"
)

seed_audits = [
    Path(p) for p in release["protected_input_sha256"]
    if Path(p).name == "T1D_FINAL_SEED_AUDIT.json"
]

need(len(seed_audits) == 1, "Protected seed audit missing")

verify(
    seed_audits[0],
    release["protected_input_sha256"][str(seed_audits[0])]
)

print("Technical archives: 96/96 PASS")
print("Historical seed audit evidence: PASS")
print("Authenticated analysis regression tests: 35/35")

print("\n=== CONSTRUCTING INDEPENDENT ROUTE AUDITOR ===")

graph_path = REPO / "inputs/utp_graph.graphml"

verify(
    graph_path,
    "ebd138a83763f11172e079f40457b371be7eebcd2e3aa018aeda13d9d70114f4"
)

DG0 = ox.load_graphml(graph_path)
UG0 = ox.convert.to_undirected(DG0)

need(
    DG0.number_of_nodes() == 474
    and DG0.number_of_edges() == 1237,
    "Frozen graph inventory mismatch"
)

def minimum_length_graph(g):

    result = nx.DiGraph()
    result.add_nodes_from(g.nodes)

    for u, v, data in g.edges(data=True):

        length = float(data["length"])

        need(
            math.isfinite(length) and length > 0,
            "Unsupported graph edge length"
        )

        directions = (
            [(u, v)] if g.is_directed()
            else [(u, v), (v, u)]
        )

        for a, b in directions:

            if (
                not result.has_edge(a, b)
                or length < result[a][b]["weight"]
            ):
                result.add_edge(a, b, weight=length)

    return result

graphs = {
    "directed": minimum_length_graph(DG0),
    "undirected": minimum_length_graph(UG0)
}

@lru_cache(maxsize=None)
def source_routes(mode, source):

    G = graphs[mode]

    dist = nx.single_source_dijkstra_path_length(
        G, source, weight="weight"
    )

    low = {source: 0.0}
    high = {source: 0.0}

    for node in sorted(dist, key=dist.get):

        if node == source:
            continue

        lo_values = []
        hi_values = []

        for predecessor in G.predecessors(node):

            if predecessor not in low:
                continue

            length = G[predecessor][node]["weight"]

            if abs(
                dist[predecessor] + length - dist[node]
            ) > 1e-9:
                continue

            wrong = (
                length
                if not DG0.has_edge(predecessor, node)
                else 0.0
            )

            lo_values.append(low[predecessor] + wrong)
            hi_values.append(high[predecessor] + wrong)

        need(
            bool(lo_values),
            "No shortest-path predecessor found"
        )

        low[node] = min(lo_values)
        high[node] = max(hi_values)

    return dist, low, high

print("Independent directed graph: PASS")
print("Independent undirected graph: PASS")

print("\n=== RECONSTRUCTING ALL PRODUCTION ENDPOINTS ===")

independent_rows = []
factor_counts = {}
group_hashes = defaultdict(set)
group_counts = Counter()
routing_counts = Counter()
route_totals = defaultdict(Counter)
diagnostic_coverage = []
archive_inventory = {}
total_requests = 0

route_path = OUT / "production_route_frequencies.csv.gz"

wait_path = OUT / "request_wait_diagnostics.jsonl.gz"
charge_path = OUT / "charging_events.jsonl.gz"

route_fields = [
    "job_id", "routing", "start_node", "end_node",
    "leg_count", "distance_m",
    "wrong_way_min_m", "wrong_way_max_m"
]

with (
    gzip.open(route_path, "wt", newline="") as route_file,
    gzip.open(wait_path, "wt") as wait_file,
    gzip.open(charge_path, "wt") as charge_file
):

    route_writer = csv.DictWriter(
        route_file, fieldnames=route_fields
    )

    route_writer.writeheader()

    for index, eid in enumerate(production_ids, 1):

        b = bindings[eid]
        r = registry[eid]
        mode = r["routing"]

        folder = CAMPAIGN / "commits" / eid

        rec, zp = verify_archive(
            folder,
            final["receipt_sha256"][eid]
        )

        rp = folder / "controller_receipt.json"

        verify(
            RECEIPTS / (eid + ".json"),
            sha(rp)
        )

        need(
            rec["phase"] == "confirmatory"
            and rec["identity"]["release_sha256"]
                == RELEASE_HASH
            and rec["identity"]["confirmatory_authorised"]
                is True
            and rec["identity"]["excluded_from_inference"]
                is False,
            "Production receipt scope mismatch"
        )

        need(
            rec["identity"]["engine_sha256"]
                == b["engine_sha256"]
            and rec["identity"]["graph_sha256"]
                == b["graph_sha256"]
            and rec["identity"]["routing"] == mode,
            "Engine, graph or routing mismatch"
        )

        need(
            rec["job"]["id"] == eid
            and str(rec["job"]["seed"]) == r["seed"],
            "Job or seed identity mismatch"
        )

        guard = rec["B6_guard"]

        need(
            guard["guard_restored"] is True
            and guard["catalogue_routing_rejections"] == 0,
            "Routing instrumentation mismatch"
        )

        if mode == "directed":
            need(
                guard["routing_calls_checked"] > 0,
                "Missing directed routing instrumentation"
            )

        with zipfile.ZipFile(zp) as z:

            names = z.namelist()
            member_hashes = rec["file_manifest"]

            need(
                len(names) == len(set(names))
                and set(names) == set(member_hashes),
                "Archive member inventory mismatch: " + eid
            )

            # Authenticate every member without extracting it.
            for name in names:

                pure = Path(name)

                need(
                    not pure.is_absolute()
                    and ".." not in pure.parts
                    and "\\" not in name,
                    "Unsafe archive member"
                )

                need(
                    digest(z.read(name))
                    == member_hashes[name],
                    "Archive member fingerprint mismatch"
                )

            def member(filename, required=True):

                suffix = "/" + eid + "/" + filename

                matches = [
                    name for name in names
                    if name.endswith(suffix)
                    or name == eid + "/" + filename
                ]

                if not matches and not required:
                    return None

                need(
                    len(matches) == 1,
                    "Missing or ambiguous member: "
                    + eid + " " + filename
                )

                return z.read(matches[0])

            canonical = member("canonical_requests.csv")
            requests = byte_rows(member("request_results.csv"))
            summaries = byte_rows(member("run_summary.csv"))

            need(
                len(summaries) == 1
                and len(requests) == 150,
                "Raw request accounting mismatch"
            )

            summary = summaries[0]

            canon_rows = byte_rows(canonical)

            need(
                len(canon_rows) == 150,
                "Canonical request count mismatch"
            )

            canonical_ids = {
                row["request_id"] for row in canon_rows
            }

            request_ids = {
                row["request_id"] for row in requests
            }

            need(
                len(canonical_ids) == 150
                and canonical_ids == request_ids,
                "Request ID mismatch"
            )

            workload_hash = digest(canonical)

            expected_workload = workloads[
                r["workload_group"]
            ]

            need(
                workload_hash
                == expected_workload["canonical_sha256"]
                == b["canonical_sha256"]
                == rec["core"]["canonical_sha256"],
                "Canonical workload binding mismatch"
            )

            need(
                expected_workload["seed"] == r["seed"]
                and expected_workload["scenario"]
                    == r["scenario"],
                "Workload group identity mismatch"
            )

            verify(
                b["canonical_workload"],
                workload_hash
            )

            completed = 0
            unserved = 0

            for row in requests:

                flag = row["request_completed"]
                status = row["completion_status"]

                if flag == "1" and status == "completed":

                    need(
                        bool(row["dropoff_time_s"])
                        and not row["failure_reason"],
                        "Invalid completed request"
                    )

                    completed += 1

                elif flag == "0" and status == "uncompleted":

                    need(
                        bool(row["failure_reason"]),
                        "Missing terminal failure reason"
                    )

                    unserved += 1

                else:
                    raise RuntimeError(
                        "Unsettled request: " + eid
                    )

            need(
                completed + unserved == 150
                and int(summary["spawned_requests"]) == 150
                and int(summary["completed_requests"])
                    == completed
                and int(summary["uncompleted_requests"])
                    == unserved
                and rec["core"]["completed_requests"]
                    == completed
                and rec["core"]["unserved_requests"]
                    == unserved,
                "Independent endpoint reconstruction mismatch"
            )

            # The engine uses S4 as its internal operating-point
            # identifier. The registered demand scenario is bound
            # independently through archive location, receipt,
            # settings identity and canonical workload.

            summary_identity_expected = {
                "run_id": eid,
                "trial_seed": r["seed"],
                "scenario": "S4",
                "algorithm": r["algorithm"],
                "fleet_size": "12",
                "trial_index": "0"
            }

            summary_identity_observed = {
                key: str(summary.get(key))
                for key in summary_identity_expected
            }

            identity_differences = {
                key: {
                    "expected": expected_value,
                    "observed": summary_identity_observed[key]
                }
                for key, expected_value
                in summary_identity_expected.items()
                if summary_identity_observed[key] != expected_value
            }

            need(
                not identity_differences,
                "Run summary identity mismatch: "
                + eid + " "
                + json.dumps(identity_differences)
            )

            # Verify demand scenario through the registered
            # scenario-specific archive location.

            summary_members = [
                name for name in names
                if tuple(Path(name).parts[-4:]) == (
                    r["scenario"],
                    "results",
                    eid,
                    "run_summary.csv"
                )
            ]

            need(
                len(summary_members) == 1,
                "Registered demand scenario archive mismatch: "
                + eid
            )

            # Verify the registered scenario in the controller
            # receipt independently of the internal S4 label.

            need(
                rec["job"]["scenario"] == r["scenario"]
                and b["job"]["scenario"] == r["scenario"]
                and rec["job"]["algorithm"] == r["algorithm"]
                and str(rec["job"]["seed"]) == r["seed"],
                "Registered scenario or job identity mismatch: "
                + eid
            )

            # Read authenticated settings from the same raw archive.

            settings = json.loads(member("run_settings.json"))

            need(
                settings["scenario"] == "S4"
                and settings["algorithm"] == r["algorithm"]
                and int(settings["trial_index"]) == 0
                and str(settings["configured_seeds"]["TRIAL_SEED"])
                    == r["seed"],
                "Internal engine settings identity mismatch: "
                + eid
            )

            network_identity = settings["network_validation"]
            registered_job = network_identity["job"]

            need(
                registered_job["scenario"] == r["scenario"]
                and registered_job["id"] == eid
                and registered_job["algorithm"] == r["algorithm"]
                and str(registered_job["seed"]) == r["seed"],
                "Archived settings demand scenario mismatch: "
                + eid
            )

            need(
                network_identity["canonical_sha256"]
                    == workload_hash
                    == b["canonical_sha256"]
                    == rec["core"]["canonical_sha256"],
                "Archived settings workload mismatch: "
                + eid
            )

            if index == 1:
                print("Internal engine scenario: S4")
                print("Registered demand scenario:",
                      r["scenario"])
                print("First archive scenario binding: PASS")

            # Reconstruct route-frequency evidence from raw legs.
            leg_data = member("leg_execution_events.csv")
            legs = byte_rows(leg_data)

            need(bool(legs), "Empty executed-leg record")

            pair_groups = defaultdict(list)
            wrong_min = 0.0
            wrong_max = 0.0
            distance_total = 0.0

            for leg in legs:

                need(
                    leg["run_id"] == eid,
                    "Leg run identity mismatch"
                )

                u = int(leg["start_node"])
                v = int(leg["end_node"])
                observed = float(leg["distance_m"])

                distances, lows, highs = source_routes(
                    mode, u
                )

                need(v in distances, "Executed route unreachable")

                close(observed, distances[v], 1e-6)

                lo = lows[v]
                hi = highs[v]

                wrong_min += lo
                wrong_max += hi
                distance_total += observed

                pair_groups[(u, v)].append(
                    (observed, lo, hi)
                )

            close(
                wrong_min,
                rec["direction_audit"]["wrong_way_min_m"],
                1e-5
            )

            close(
                wrong_max,
                rec["direction_audit"]["wrong_way_max_m"],
                1e-5
            )

            if mode == "directed":
                need(
                    wrong_min == 0 and wrong_max == 0,
                    "Directed wrong-way exposure detected"
                )

            for (u, v), values in sorted(pair_groups.items()):

                route_writer.writerow({
                    "job_id": eid,
                    "routing": mode,
                    "start_node": u,
                    "end_node": v,
                    "leg_count": len(values),
                    "distance_m":
                        math.fsum(x[0] for x in values),
                    "wrong_way_min_m":
                        math.fsum(x[1] for x in values),
                    "wrong_way_max_m":
                        math.fsum(x[2] for x in values)
                })

            route_totals[mode]["legs"] += len(legs)
            route_totals[mode]["distance_m"] += distance_total
            route_totals[mode]["wrong_way_min_m"] += wrong_min
            route_totals[mode]["wrong_way_max_m"] += wrong_max

            coverage = {"job_id": eid, "routing": mode}

            for filename, stream in (
                ("request_wait_diagnostics.csv", wait_file),
                ("charging_events.csv", charge_file)
            ):

                data = member(filename, required=False)

                diagnostic_rows = (
                    byte_rows(data) if data is not None else []
                )

                coverage[filename] = {
                    "present": data is not None,
                    "rows": len(diagnostic_rows)
                }

                for row in diagnostic_rows:

                    stream.write(json.dumps({
                        "job_id": eid,
                        "routing": mode,
                        "record": row
                    }) + "\n")

            diagnostic_coverage.append(coverage)

        reconstructed = {
            "job_id": eid,
            "seed": r["seed"],
            "routing": mode,
            "fleet_id": r["fleet_id"],
            "port_id": r["port_id"],
            "scenario": r["scenario"],
            "algorithm": r["algorithm"],
            "requests": "150",
            "unserved_requests": str(unserved),
            "canonical_sha256": workload_hash,
            "engine_sha256": b["engine_sha256"],
            "graph_sha256": b["graph_sha256"],
            "receipt_sha256": sha(rp)
        }

        for key, expected in reconstructed.items():

            need(
                ep[eid][key] == expected,
                "Endpoint field mismatch: " + eid + " " + key
            )

        independent_rows.append(reconstructed)

        key = (
            int(r["seed_index"]),
            mode,
            r["scenario"],
            r["algorithm"],
            r["fleet_id"],
            r["port_id"]
        )

        need(
            key not in factor_counts,
            "Duplicate factorial configuration"
        )

        factor_counts[key] = unserved

        group_hashes[r["workload_group"]].add(workload_hash)
        group_counts[r["workload_group"]] += 1
        routing_counts[mode] += 1

        total_requests += 150

        archive_inventory[eid] = {
            "archive_sha256": rec["archive_sha256"],
            "receipt_sha256": sha(rp),
            "members_verified": len(member_hashes)
        }

        if index % 100 == 0 or index == 1536:
            print(
                "Raw production archives independently verified:",
                index, "/1536"
            )

need(
    len(independent_rows) == 1536
    and len(factor_counts) == 1536
    and total_requests == 230400,
    "Independent endpoint inventory incomplete"
)

need(
    routing_counts == {"directed": 768, "undirected": 768},
    "Routing balance mismatch"
)

need(
    len(group_hashes) == 96
    and all(len(v) == 1 for v in group_hashes.values())
    and all(n == 16 for n in group_counts.values()),
    "Paired workload identity mismatch"
)

need(
    len({r["seed"] for r in registry.values()}) == 32,
    "Independent seed count mismatch"
)

INDEPENDENT_ENDPOINTS = OUT / "independent_endpoints.csv"

with INDEPENDENT_ENDPOINTS.open("x", newline="") as f:

    writer = csv.DictWriter(
        f, fieldnames=list(independent_rows[0])
    )

    writer.writeheader()
    writer.writerows(independent_rows)

write_json(
    OUT / "archive_verification.json",
    archive_inventory
)

write_json(
    OUT / "diagnostic_coverage.json",
    diagnostic_coverage
)

route_summary = {
    mode: dict(totals)
    for mode, totals in route_totals.items()
}

for mode, totals in route_summary.items():

    totals["wrong_way_min_pct"] = (
        100 * totals["wrong_way_min_m"]
        / totals["distance_m"]
    )

    totals["wrong_way_max_pct"] = (
        100 * totals["wrong_way_max_m"]
        / totals["distance_m"]
    )

write_json(OUT / "route_audit.json", route_summary)

print("\n=== FINAL PRE-ANALYSIS INTEGRITY GATE ===")
print("Production archives: 1536/1536 PASS")
print("All archive member hashes: PASS")
print("Independent endpoints: 1536/1536 PASS")
print("Raw terminal requests: 230400/230400 PASS")
print("Paired workload groups: 96/96 PASS")
print("Independent routing reconstruction: PASS")
print("Directed wrong-way exposure: ZERO")

verify(ENDPOINTS, final["endpoints_sha256"])

for p, expected in release["protected_input_sha256"].items():
    verify(p, expected)

print("\n=== RUNNING FROZEN STATISTICAL ANALYSIS ===")

FROZEN_RESULT = OUT / "T1D_FROZEN_ANALYSIS.json"

subprocess.run(
    [
        sys.executable, "-I", "-B",
        str(ANALYSIS),
        str(ENDPOINTS),
        str(REGISTRY),
        str(WORKLOADS),
        str(RELEASE),
        str(RECEIPTS),
        str(FROZEN_RESULT)
    ],
    check=True
)

official = read(FROZEN_RESULT)

print("Frozen statistical analysis: COMPLETE")

print("\n=== INDEPENDENT PRIMARY ESTIMAND RECOMPUTATION ===")

scenarios = ["nominal", "academic", "hostel"]
algorithms = ["greedy", "hungarian"]

def block_contrast(seed, mode, scenario, algorithm):

    def count(fleet, port):
        return factor_counts[
            (
                seed, mode, scenario, algorithm,
                fleet, port
            )
        ]

    return (
        count("Fplus", "Pminus")
        - count("Fplus", "Pplus")
        + count("Fminus", "Pplus")
        - count("Fminus", "Pminus")
    )

def seed_contrast(seed, mode):

    numerator = sum(
        block_contrast(seed, mode, scenario, algorithm)
        for scenario, algorithm in product(
            scenarios, algorithms
        )
    )

    # 100 / (150 requests × 2 contrasts × 6 strata).
    return numerator / 18.0

AU = [
    seed_contrast(k, "undirected")
    for k in range(32)
]

AD = [
    seed_contrast(k, "directed")
    for k in range(32)
]

DA = [d-u for d, u in zip(AD, AU)]

def independent_interval(values):

    n = len(values)
    mean = statistics.mean(values)
    sd = statistics.stdev(values)
    se = sd / math.sqrt(n)

    tq = float(stdtrit(n-1, 0.9875))

    return {
        "n": n,
        "mean_pp": mean,
        "sd_pp": sd,
        "se_pp": se,
        "t_quantile": tq,
        "interval_level": 0.975,
        "degenerate_constant": sd <= 1e-12,
        "interval_pp": (
            None if sd <= 1e-12
            else [mean - tq*se, mean + tq*se]
        ),
        "seed_values_pp": values
    }

def compare_estimates(a, b):

    for key in ("mean_pp", "sd_pp", "se_pp", "t_quantile"):
        close(a[key], b[key])

    need(
        a["n"] == b["n"] == 32
        and a["degenerate_constant"]
            == b["degenerate_constant"],
        "Primary estimand accounting mismatch"
    )

    if a["interval_pp"] is None:

        need(
            b["interval_pp"] is None,
            "Degenerate interval mismatch"
        )

    else:

        for x, y in zip(a["interval_pp"], b["interval_pp"]):
            close(x, y)

    need(
        len(a["seed_values_pp"])
        == len(b["seed_values_pp"]) == 32,
        "Seed contrast coverage mismatch"
    )

    for x, y in zip(
        a["seed_values_pp"], b["seed_values_pp"]
    ):
        close(x, y)

independent = {
    "A_D": independent_interval(AD),
    "dA": independent_interval(DA),
    "A_U": independent_interval(AU)
}

compare_estimates(
    independent["A_D"],
    official["primary"]["A_D"]
)

compare_estimates(
    independent["dA"],
    official["primary"]["dA"]
)

compare_estimates(
    independent["A_U"],
    official["descriptive"]["A_U_fresh_seed_replication"]
)

print("Directed mismatch penalty: AGREES")
print("Paired routing interaction: AGREES")
print("Undirected fresh-seed replication: AGREES")
print("All 96 seed-level contrasts: AGREE")
print("All primary confidence intervals: AGREE")

def classify_directed(est):

    if est["degenerate_constant"]:
        return "DEGENERATE_CONSTANT_CONTRAST"

    lo, hi = est["interval_pp"]

    if hi < 0:
        return "reversed"

    if lo > 0:

        if lo >= 0.5:
            return "positive_practically_relevant"

        if hi < 0.5:
            return "positive_below_practical_reference"

        return "positive_size_uncertain"

    if -0.5 < lo and hi < 0.5:
        return "null_within_practical_reference"

    return "inconclusive"

def classify_change(est):

    if est["degenerate_constant"]:
        return "DEGENERATE_CONSTANT_CONTRAST"

    lo, hi = est["interval_pp"]

    if hi < 0:

        return (
            "lower_under_directed_within_reference"
            if lo > -0.5
            else "lower_under_directed"
        )

    if lo > 0:

        return (
            "higher_under_directed_within_reference"
            if hi < 0.5
            else "higher_under_directed"
        )

    if -0.5 < lo and hi < 0.5:
        return "no_material_change"

    return "unresolved"

independent["A_D"]["classification"] = classify_directed(
    independent["A_D"]
)

independent["dA"]["classification"] = classify_change(
    independent["dA"]
)

for key in ("A_D", "dA"):

    need(
        independent[key]["classification"]
        == official["primary"][key]["classification"],
        "Interpretation classification mismatch"
    )

print("Preregistered interpretation classifications: AGREE")

print("\n=== INDEPENDENT BOOTSTRAP RECOMPUTATION ===")

def independent_bootstrap(values):

    rng = np.random.default_rng(20261213)

    indices = rng.integers(
        0, 32, size=(20000, 32)
    )

    means = sorted(
        math.fsum(values[int(i)] for i in sample) / 32
        for sample in indices
    )

    def quantile(p):

        pos = (len(means)-1)*p
        lower = math.floor(pos)
        upper = math.ceil(pos)
        weight = pos-lower

        return (
            means[lower]*(1-weight)
            + means[upper]*weight
        )

    return [quantile(0.0125), quantile(0.9875)]

bootstrap_results = {}

for key, values in (("A_D", AD), ("dA", DA)):

    interval = independent_bootstrap(values)

    for a, b in zip(
        interval,
        official["descriptive"][
            "bootstrap_97.5_percentile"
        ][key]
    ):
        close(a, b)

    bootstrap_results[key] = interval

print("Bootstrap replications: 20000 per estimand")
print("Bootstrap intervals: AGREE")

independent["bootstrap_97.5_percentile"] = bootstrap_results

write_json(
    OUT / "T1D_INDEPENDENT_ANALYSIS.json",
    independent
)

with (OUT / "seed_level_contrasts.csv").open(
    "x", newline=""
) as f:

    writer = csv.writer(f)

    writer.writerow([
        "seed_index",
        "A_U_pp",
        "A_D_pp",
        "dA_pp"
    ])

    for k in range(32):

        writer.writerow([
            k, AU[k], AD[k], DA[k]
        ])

print("\n=== FINAL PROTECTION CHECK ===")

for p, expected in release["protected_input_sha256"].items():
    verify(p, expected)

verify(RELEASE, RELEASE_HASH)
verify(ENDPOINTS, final["endpoints_sha256"])
verify(PROD, final["production_report_sha256"])

need(
    tree_manifest(PRESERVED) == read(MANIFEST),
    "Interrupted campaign evidence changed"
)

for eid, expected in final["receipt_sha256"].items():

    verify(
        CAMPAIGN / "commits" / eid
        / "controller_receipt.json",
        expected
    )

print("Frozen inputs: UNCHANGED")
print("Interrupted campaign: UNCHANGED")
print("Production receipts: UNCHANGED")

summary = {
    "status": "STEP_05_COMPLETE_MANUSCRIPT_PENDING",
    "recorded_utc":
        datetime.now(timezone.utc).isoformat(),
    "release_sha256": RELEASE_HASH,
    "step04_final_acceptance_sha256": sha(FINAL),
    "frozen_analysis_sha256": sha(FROZEN_RESULT),
    "independent_analysis_sha256":
        sha(OUT / "T1D_INDEPENDENT_ANALYSIS.json"),
    "original_analysis_source_sha256": sha(ANALYSIS),
    "production_jobs": 1536,
    "production_archives_verified": 1536,
    "terminal_requests_verified": total_requests,
    "independent_endpoints_verified": 1536,
    "workload_groups_verified": 96,
    "independent_seeds": 32,
    "primary_estimands_agree": True,
    "bootstrap_intervals_agree": True,
    "primary_numeric_tolerance_pp": 1e-9,
    "routing_reconstruction_agrees": True,
    "directed_wrong_way_distance_m": 0,
    "technical_executions_retained": 96,
    "preserved_historical_simulations": 29664,
    "interrupted_production_commits_excluded": 10,
    "approved_full_production_restarts": 1,
    "additional_simulations_executed": 0,
    "frozen_inputs_modified": 0,
    "G5_field_verification_performed": False,
    "historical_seed_audit_evidence_authenticated": True,
    "historical_seed_audit_reexecuted_here": False,
    "independent_recomputation_scope":
        "Separately implemented archive extraction, route "
        "reconstruction, contrasts, t intervals, "
        "classifications and bootstrap aggregation; shared "
        "scientific libraries and identical archived inputs.",
    "diagnostic_export_format":
        "Normalized route-frequency CSV and lossless "
        "JSONL diagnostic records. Historical Stage 3/5 "
        "format equivalence not established here.",
    "route_audit": route_summary,
    "output_directory": str(OUT)
}

write_json(
    OUT / "STEP_05_FINAL_ACCEPTANCE.json",
    summary
)

with (OUT / "SHA256SUMS.txt").open("x") as f:

    for p in sorted(OUT.iterdir()):

        if p.is_file() and p.name != "SHA256SUMS.txt":

            f.write(sha(p) + "  " + p.name + "\n")

print("\n=== STEP 05 SCIENTIFIC RESULTS ===")

for key, est in independent.items():

    if key == "bootstrap_97.5_percentile":
        continue

    print("\nEstimand:", key)
    print("Mean (percentage points):", est["mean_pp"])
    print("Seed-level SD:", est["sd_pp"])
    print("97.5% interval:", est["interval_pp"])

    if "classification" in est:
        print("Classification:", est["classification"])

print("\n=== COMPLETE FROZEN ANALYSIS JSON ===")
print(json.dumps(official, indent=2))

print("\n=== ROUTE EXPOSURE RESULTS ===")
print(json.dumps(route_summary, indent=2))

print("\n=== STEP 05 FINAL ACCEPTANCE RESULTS ===")
print("Production archives: 1536/1536 PASS")
print("Independent endpoint reconstruction: 1536/1536 PASS")
print("Terminal requests verified: 230400")
print("Workload groups: 96/96 PASS")
print("Independent seeds: 32")
print("Primary estimands: AGREEMENT")
print("Bootstrap intervals: AGREEMENT")
print("Directed wrong-way exposure: ZERO")
print("Additional simulations executed: 0")
print("Frozen inputs modified: 0")
print("Output directory:", OUT)
print("Frozen analysis:", FROZEN_RESULT)
print("Frozen analysis SHA256:", sha(FROZEN_RESULT))
print("Acceptance report:", OUT / "STEP_05_FINAL_ACCEPTANCE.json")
print("Acceptance report SHA256:",
      sha(OUT / "STEP_05_FINAL_ACCEPTANCE.json"))
print("STATUS: STEP_05_COMPLETE_MANUSCRIPT_PENDING")

LOCK.close()
