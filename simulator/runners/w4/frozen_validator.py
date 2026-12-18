#!/usr/bin/env python3
"""Study 2 isolated pilot runner. No automatic simulation execution."""

import argparse
import csv
import hashlib
import importlib.util
import json
import logging
import math
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLAN = ROOT / "pilot_plan.json"
MANIFEST = ROOT / "source_manifest.json"
LEDGER = ROOT / "pilot_results.jsonl"

PLAN_SHA = (
    "8e91a0a0ec7303606a3bfbc70c19c31adb25e80a03b86ca784e2e693c7fcc3c6"
)
MANIFEST_SHA = (
    "f4ca61469520d7913b235303f3a36b965e48ca3dc45b7a331284421bda1d1fd4"
)

SCENARIOS = ("nominal", "academic", "hostel")
ALGORITHMS = ("greedy", "hungarian")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def csv_rows(path):
    with Path(path).open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def number(value):
    result = float(value)
    assert math.isfinite(result), f"Nonfinite number: {value}"
    return result


def reserved_seed(index):
    namespace = "UGV-STUDY2-F6.3D-SEED-POOL-V1"
    message = f"{namespace}|PILOT|{index:04d}"
    digest = hashlib.sha256(message.encode()).digest()
    return int.from_bytes(digest[:8], "big") & ((1 << 63) - 1)


def check_scenarios(manifest):
    nominal_rows = csv_rows(
        ROOT / "nominal" / "hotspot_locations.csv"
    )

    assert len(nominal_rows) == 87

    baseline = defaultdict(Decimal)
    total = Decimal(0)

    for row in nominal_rows:
        weight = Decimal(row["demand_weight"] or "0")
        assert weight >= 0
        baseline[row["node"]] += weight
        total += weight

    assert total == Decimal(173)

    for scenario in SCENARIOS:
        directory = ROOT / scenario

        assert directory.is_dir()
        assert not directory.is_symlink()
        assert (directory / "results").is_dir()
        assert not (directory / "results").is_symlink()

        for name, expected in (
            manifest["original_source_sha256"].items()
        ):
            if name == "hotspot_locations.csv":
                continue

            path = directory / name
            assert path.is_file() and not path.is_symlink()
            assert sha(path) == expected, (
                f"Source changed: {scenario}/{name}"
            )

        hotspot = directory / "hotspot_locations.csv"
        assert hotspot.is_file() and not hotspot.is_symlink()

        expected_hotspot = manifest["scenarios"][scenario][
            "hotspot_sha256"
        ]

        assert sha(hotspot) == expected_hotspot

        rows = csv_rows(hotspot)
        assert len(rows) == 87

        shifted = defaultdict(Decimal)
        shifted_total = Decimal(0)

        for original, row in zip(nominal_rows, rows):
            assert {
                k: v for k, v in original.items()
                if k != "demand_weight"
            } == {
                k: v for k, v in row.items()
                if k != "demand_weight"
            }

            weight = Decimal(row["demand_weight"] or "0")
            assert weight >= 0

            shifted[row["node"]] += weight
            shifted_total += weight

        assert shifted_total == Decimal(173)

        active = {
            node for node, weight in shifted.items()
            if weight > 0
        }
        assert len(active) == 73

        tv = sum(
            (
                abs(
                    shifted[node] / shifted_total
                    - baseline[node] / total
                )
                for node in baseline
            ),
            Decimal(0),
        ) / 2

        expected_tv = (
            Decimal(0) if scenario == "nominal"
            else Decimal("0.20")
        )

        assert abs(tv - expected_tv) < Decimal("1e-9")

        print(
            f"SCENARIO {scenario}: "
            f"rows=87 weight=173 active_nodes=73 "
            f"TV={float(tv):.12f} PASS"
        )


def preflight():
    assert PLAN.is_file() and not PLAN.is_symlink()
    assert MANIFEST.is_file() and not MANIFEST.is_symlink()

    assert sha(PLAN) == PLAN_SHA, "Pilot plan changed"
    assert sha(MANIFEST) == MANIFEST_SHA, "Source manifest changed"

    plan = read_json(PLAN)
    manifest = read_json(MANIFEST)

    assert plan["expected_runs"] == 192
    assert len(plan["runs"]) == 192
    assert len(plan["trial_seeds"]) == 16
    assert tuple(plan["scenario_ids"]) == SCENARIOS
    assert len(plan["designs"]) == 2

    assert plan["trial_seeds"] == [
        reserved_seed(i) for i in range(16)
    ]

    assert plan["status"] == (
        "STAGING_ONLY_NO_EXECUTION_AUTHORIZED"
    )

    assert manifest["expected_runs"] == 192

    for design in plan["designs"].values():
        sites = design["sites"]
        ports = design["ports"]

        assert len(sites) == len(set(sites)) == 3
        assert set(sites) == set(ports)
        assert sum(ports.values()) == 6
        assert all(type(v) is int and v > 0 for v in ports.values())

    keys = set()

    for index, run in enumerate(plan["runs"]):
        assert run["scenario_id"] in SCENARIOS
        assert run["design_id"] in plan["designs"]
        assert run["algorithm"] in ALGORITHMS
        assert run["simulator_scenario"] == "S4"

        trial = run["trial_index"]
        assert type(trial) is int and 0 <= trial < 16
        assert run["trial_seed"] == plan["trial_seeds"][trial]

        key = (
            run["scenario_id"],
            run["design_id"],
            run["trial_seed"],
            run["algorithm"],
        )

        assert key not in keys, f"Duplicate run at {index}"
        keys.add(key)

    assert len(keys) == 192

    check_scenarios(manifest)

    print("Pilot plan SHA256: PASS")
    print("Source manifest SHA256: PASS")
    print("Unique planned runs: 192 PASS")
    print("Reserved PILOT seeds: 16 PASS")

    return plan


def validate_archive(folder, run, plan, sim=None):
    folder = Path(folder).resolve()
    directory = ROOT / run["scenario_id"]

    assert folder.parent == (directory / "results").resolve()
    assert folder.is_dir() and not folder.is_symlink()
    assert not any(path.is_symlink() for path in folder.rglob("*"))

    status = read_json(folder / "headless_status.json")
    settings = read_json(folder / "run_settings.json")
    charging = read_json(folder / "charging_port_stats.json")

    summaries = csv_rows(folder / "run_summary.csv")
    vehicles = csv_rows(folder / "vehicle_results.csv")
    requests = csv_rows(folder / "canonical_requests.csv")

    assert status["status"] == "completed"
    assert str(status["run_id"]) == folder.name
    assert len(summaries) == 1
    assert len(vehicles) == 12
    assert len(requests) == EXPECTED_REQUESTS

    seed = run["trial_seed"]
    trial = run["trial_index"]
    algorithm = run["algorithm"]

    assert str(settings["algorithm"]).lower() == algorithm
    assert int(settings["trial_index"]) == trial
    assert plan["trial_seeds"][trial] == seed

    for record in (settings, status):
        if record.get("trial_seed") is not None:
            assert int(record["trial_seed"]) == seed

    assert all(int(v["trial_seed"]) == seed for v in vehicles)

    source = settings["backend_source"]
    manifest = read_json(MANIFEST)
    expected_app = manifest["original_source_sha256"]["app.py"]

    assert source["sha256"] == expected_app

    snapshot_name = source["snapshot_filename"]
    assert Path(snapshot_name).name == snapshot_name
    assert sha(folder / snapshot_name) == expected_app

    cfg = settings["scenario_config"]

    assert int(cfg["vehicles"]) == 12
    assert int(cfg["requests"]) == EXPECTED_REQUESTS
    assert list(cfg["initial_soc_range"]) == [EXPECTED_SOC, EXPECTED_SOC]

    design = plan["designs"][run["design_id"]]
    expected_ports = design["ports"]

    portmap = {
        str(site): int(count)
        for site, count in charging[
            "research_charger_ports"
        ].items()
    }

    assert portmap == expected_ports
    assert sum(portmap.values()) == 6

    home_counts = Counter(
        v["home_depot_id"] for v in vehicles
    )

    assert home_counts == Counter(dict(zip(design["sites"], design["fleet"])))

    if sim is not None:
        ok, reason = sim._research_validate_charging_port_report(
            charging, settings, folder.name
        )
        assert ok, f"Charging validation failed: {reason}"

    summary = summaries[0]

    assert summary["reserve_policy_id"] == (
        "hard_floor_aux_shutdown_v4"
    )
    assert int(summary["corrected_output_schema_version"]) == 3
    assert number(summary["pickup_wait_incomplete_count"]) == 0

    assert len({v["vehicle_id"] for v in vehicles}) == 12

    reserve = 1800.0
    energy_totals = [0.0, 0.0, 0.0]
    shutdowns = recoveries = at_end = 0

    for vehicle in vehicles:
        assert vehicle["reserve_policy_id"] == (
            "hard_floor_aux_shutdown_v4"
        )
        assert int(
            vehicle["corrected_output_schema_version"]
        ) == 3

        minimum = number(vehicle["minimum_SOC_Wh"])
        final = number(vehicle["final_SOC_Wh"])

        assert minimum >= reserve - 1e-5
        assert final >= reserve - 1e-5
        assert minimum <= final + 1e-5

        energy = [
            number(vehicle[field])
            for field in (
                "parked_load_requested_Wh",
                "parked_load_served_Wh",
                "parked_load_shed_Wh",
            )
        ]

        assert min(energy) >= -1e-6
        assert abs(energy[0] - energy[1] - energy[2]) <= 1e-4

        for i in range(3):
            energy_totals[i] += energy[i]

        shutdowns += int(
            vehicle["low_energy_shutdown_events"]
        )
        recoveries += int(
            vehicle["low_energy_recovery_events"]
        )
        at_end += int(
            vehicle["low_energy_shutdown_at_end"]
        )

    for field, total in zip(
        (
            "total_parked_load_requested_Wh",
            "total_parked_load_served_Wh",
            "total_parked_load_shed_Wh",
        ),
        energy_totals,
    ):
        assert abs(number(summary[field]) - total) <= 1e-3

    assert int(
        summary["total_low_energy_shutdown_events"]
    ) == shutdowns

    assert int(
        summary["total_low_energy_recovery_events"]
    ) == recoveries

    assert int(
        summary["vehicles_in_low_energy_shutdown_at_end"]
    ) == at_end

    completed = int(status["completed_requests"])
    assert 0 <= completed <= EXPECTED_REQUESTS

    waiting = number(
        summary["mean_deadline_limited_pickup_wait_s"]
    )
    assert 0 <= waiting <= 480.000001

    queue = math.fsum(
        number(
            charging["charging_queue_statistics"][
                "queued_vehicle_seconds"
            ][site]
        )
        for site in design["sites"]
    )
    assert queue >= 0

    return {
        "scenario_id": run["scenario_id"],
        "design_id": run["design_id"],
        "trial_index": trial,
        "trial_seed": seed,
        "algorithm": algorithm,
        "run_id": folder.name,
        "results_dir": str(folder),
        "canonical_sha256": sha(
            folder / "canonical_requests.csv"
        ),
        "completed_requests": completed,
        "unserved_requests": EXPECTED_REQUESTS - completed,
        "waiting_s": waiting,
        "queued_vehicle_seconds": queue,
        "parked_load_shed_Wh": energy_totals[2],
        "shutdown_events": shutdowns,
        "recovery_events": recoveries,
        "shutdown_at_end": at_end,
    }


def audit_ledger(plan):
    records = {}
    demand_hashes = {}

    if LEDGER.exists():
        assert LEDGER.is_file() and not LEDGER.is_symlink()

        with LEDGER.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                assert line.strip(), (
                    f"Empty journal line {line_number}"
                )

                saved = json.loads(line)
                index = saved["run_index"]

                assert type(index) is int
                assert 0 <= index < 192
                assert index not in records

                run = plan["runs"][index]

                actual = validate_archive(
                    saved["results_dir"], run, plan
                )

                for field, value in actual.items():
                    assert saved[field] == value, (
                        f"Archive changed: run {index}, {field}"
                    )

                demand_key = (
                    run["scenario_id"],
                    run["trial_seed"],
                )

                previous = demand_hashes.get(demand_key)

                if previous is not None:
                    assert previous == actual["canonical_sha256"], (
                        f"Demand mismatch for {demand_key}"
                    )

                demand_hashes[demand_key] = actual[
                    "canonical_sha256"
                ]
                records[index] = saved

    # Unjournaled result folders require manual review.
    # Never silently rerun or adopt them.
    known_folders = {
        Path(record["results_dir"]).resolve()
        for record in records.values()
    }

    for scenario in SCENARIOS:
        results = ROOT / scenario / "results"

        for path in results.iterdir():
            assert path.is_dir() and not path.is_symlink()
            assert path.resolve() in known_folders, (
                f"Unjournaled result folder: {path}"
            )

    print("Validated journal records:", len(records))
    print("Canonical demand consistency: PASS")
    print("Unjournaled result folders: 0")

    return records, demand_hashes


def execute_one(index, plan):
    assert 0 <= index < len(plan["runs"])

    records, demand_hashes = audit_ledger(plan)

    if index in records:
        print(f"ALREADY VALIDATED: run index {index}")
        return

    run = plan["runs"][index]
    scenario = run["scenario_id"]
    directory = ROOT / scenario

    print("EXECUTING ONE AUTHORIZED PILOT RUN")
    print("Run index:", index)
    print("Demand scenario:", scenario)
    print("Design:", run["design_id"])
    print("Trial seed:", run["trial_seed"])
    print("Algorithm:", run["algorithm"])

    os.chdir(directory)
    sys.path.insert(0, str(directory))

    spec = importlib.util.spec_from_file_location(
        f"study2_pilot_{scenario}_sim",
        directory / "app.py",
    )

    assert spec is not None and spec.loader is not None

    sim = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = sim
    spec.loader.exec_module(sim)

    logging.disable(logging.INFO)

    sim.TRIAL_SEEDS = list(plan["trial_seeds"])
    assert sim.TRIAL_SEEDS[run["trial_index"]] == (
        run["trial_seed"]
    )

    sim.initialise_benchmark()

    config = sim.EXPERIMENT_CONFIG["S4"]

    assert config["vehicles"] == 12
    assert config["requests"] == 100

    sim.EXPERIMENT_CONFIG["S4"] = {
        **config,
        "initial_soc_range": [0.25, 0.25],
    }

    reserve = (
        float(sim.BATTERY_CAPACITY_WH)
        * float(sim.BATTERY_RESERVE_FRACTION)
    )

    assert math.isclose(reserve, 1800.0, abs_tol=1e-6)

    design = plan["designs"][run["design_id"]]
    sites = design["sites"]
    ports = design["ports"]

    sim.RESEARCH_CHARGER_PORT_COUNTS = dict(ports)

    sim.configure_research_depots(
        list(sites),
        [site for site in sites for _ in range(4)],
    )

    assert sim._research_charger_port_mapping() == ports

    result = sim.run_headless(
        "S4",
        run["algorithm"],
        run["trial_index"],
        max_sim_s=14400,
        flush_every=200,
        record_velocity=False,
    )

    assert result["status"] == "completed", result

    record = validate_archive(
        result["results_dir"], run, plan, sim=sim
    )

    assert record["run_id"] == str(result["run_id"])

    demand_key = (
        run["scenario_id"],
        run["trial_seed"],
    )

    previous = demand_hashes.get(demand_key)

    if previous is not None:
        assert previous == record["canonical_sha256"], (
            "Canonical demand differs across matched runs"
        )

    record["run_index"] = index

    # Journal only after all validation succeeds.
    # Append and fsync to support safe resumption.
    with LEDGER.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(record, sort_keys=True) + "\n"
        )
        handle.flush()
        os.fsync(handle.fileno())

    print("VALIDATED_RUN_JOURNALED:", index)
    print("Unserved requests:", record["unserved_requests"])
    print("Canonical demand SHA256:",
          record["canonical_sha256"])


def main():
    parser = argparse.ArgumentParser(
        description="Study 2 isolated pilot runner"
    )

    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Read-only validation; no simulation",
    )

    parser.add_argument(
        "--execute-one",
        type=int,
        metavar="INDEX",
        help="Execute exactly one planned simulation",
    )

    parser.add_argument(
        "--authorize-simulation",
        action="store_true",
        help="Required together with --execute-one",
    )

    args = parser.parse_args()

    if args.execute_one is None:
        if args.authorize_simulation:
            parser.error(
                "Authorization flag requires --execute-one"
            )

        print("===== STUDY 2 PILOT READ-ONLY PREFLIGHT =====")
        plan = preflight()
        audit_ledger(plan)

        print("PILOT_RUNNER_PREFLIGHT_PASSED")
        print("NO_SIMULATIONS_EXECUTED")
        print("NO_FILES_WRITTEN_BY_PREFLIGHT")
        return

    if args.preflight:
        parser.error(
            "Choose preflight or execute-one, not both"
        )

    if not args.authorize_simulation:
        parser.error(
            "Simulation execution requires "
            "--authorize-simulation"
        )

    plan = preflight()
    execute_one(args.execute_one, plan)


if __name__ == "__main__":
    raise SystemExit('Archive validator only. Use the approved W2 controller.')

EXPECTED_REQUESTS = 100
EXPECTED_SOC = 0.25
