from pathlib import Path
import argparse
import csv
import fcntl
import hashlib
import importlib.util
import importlib.metadata
import platform
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
import time

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
SCENARIOS = ["nominal", "academic", "hostel"]
ALGORITHMS = ["greedy", "hungarian"]

CELLS = {
    "A": {"sites": ["P02", "P08", "P16"], "counts": [1, 2, 3]},
    "B": {"sites": ["P03", "P08", "P16"], "counts": [2, 2, 2]},
    "D2": {"sites": ["P02", "P07", "P16"], "counts": [2, 2, 2]},
    "A_balanced": {"sites": ["P02", "P08", "P16"], "counts": [2, 2, 2]},
    "B_unequal": {"sites": ["P03", "P08", "P16"], "counts": [1, 2, 3]},
}

CONDITIONS = {
    "soc25_n100": {"soc": 0.25, "requests": 100},
    "soc50_n100": {"soc": 0.50, "requests": 100},
    "soc25_n150": {"soc": 0.25, "requests": 150},
    "soc50_n150": {"soc": 0.50, "requests": 150},
}

def need(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    return json.loads(Path(path).read_text())

def rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def durable(path, data):
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix=".pending_", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.link(temporary, path)
    finally:
        os.unlink(temporary)

    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def design_id(cell):
    return (
        "_".join(cell["sites"])
        + "__"
        + "_".join(map(str, cell["counts"]))
    )

def derive(namespace, role, index):
    message = f"{namespace}|{role}|{index:04d}"
    return (
        int.from_bytes(hashlib.sha256(message.encode()).digest()[:8], "big")
        & ((1 << 63) - 1)
    )

def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-5)

def environment():
    packages = {}
    for name in ("numpy", "scipy", "pandas", "networkx", "osmnx", "fastapi", "pydantic", "uvicorn", "shapely"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    return {"python": platform.python_version(), "executable": sys.executable, "packages": packages}

def disk_guard():
    need(shutil.disk_usage(BASE).free >= 5 * 1024**3 + 64 * 1024**2, "Disk reserve guard; preserve all evidence")

def prepare(root):
    root = Path(root).resolve()
    old = root / "revisions/soc_demand_sensitivity_P6mb32"
    strengthening = root / "revisions/q1_strengthening_RsCD7Y"
    selection = strengthening / "selection_replication_lvOhKV"
    need(not (BASE / "protocol.json").exists(), "Already prepared; never overwrite")
    need(shutil.disk_usage(BASE).free >= 12 * 1024**3, "Insufficient free disk for preparation")
    protected = {}
    def protect(path, expected=None):
        path = Path(path).resolve()
        need(path.is_file(), f"Missing input: {path}")
        d = sha(path)
        need(expected is None or d == expected, f"Changed input: {path}")
        protected[str(path)] = d
        return path

    protect(old / "runner.py", "c67ee826021b3007e144e6b4bba98c48af05bb50801158d755c92a51fa0e0df3")
    previous = read(protect(old / "protocol.json", "0d8fac5d9177c184f72e696909670b68cf040430f17b9654f22890a4e0c528c9"))
    sel = read(protect(selection / "protocol.json", "38a459e93b6a49159eb4240ad3949d90bec9261ebab94ed8e0e63c413f41bbaf"))
    execution = read(protect(selection / "execution_plan.json", "c7c1c2112accbb1fb6b8999ab1ae3716bc7f942ed758ce9a7238dc221aec2b3b"))["payload"]
    completion = read(protect(selection / "completion_receipt.json"))["payload"]
    need(completion["completed_runs"] == 40332, "Selection campaign incomplete")
    need(len(list((old / "receipts").glob("*.json"))) == 4620, "Sensitivity campaign incomplete")
    need(environment() == execution["environment"], "Python environment differs from reviewed selection campaign")
    for filename, expected in previous["protected_original_files"].items():
        protect(filename, expected)
    for filename, expected in previous["fingerprints"].items():
        protect(old / filename, expected)

    original = read(protect(root / "study2_main_v1/protocol_frozen_v1.json", "758725d8beae316ecdfb357ea22b949c64e6262d697248fb69986d004eb04a2d"))
    reserv = original["seed_reservation"]
    prior = set()
    for role, count in [(reserv["development_role"], reserv["development_count"]), (reserv["heldout_role"], reserv["heldout_count"]), ("PILOT", reserv["pilot_count_excluded"])]:
        prior.update(derive(reserv["namespace"], role, i) for i in range(count))
    seed_fields = {"seed", "seeds", "trial_seed", "trial_seeds", "development_seeds", "validation_seeds", "replay_seeds", "random_search_seed"}
    def collect(obj):
        if isinstance(obj, dict):
            for k,v in obj.items():
                if k in seed_fields:
                    if type(v) is int: prior.add(v)
                    if isinstance(v, list): prior.update(x for x in v if type(x) is int)
                collect(v)
        elif isinstance(obj, list):
            for x in obj: collect(x)
    seed_sources = [Path(p) for p in sel["earlier_seed_sources_checked"]] + [selection / "protocol.json", selection / "execution_plan.json", strengthening / "constraint_overlap_j725fk/protocol.json", strengthening / "constraint_overlap_j725fk/constraint_protocol.json"]
    for path in seed_sources:
        expected = sel["input_sha256"].get(str(path))
        collect(read(protect(path, expected)))
    # Any seed collision is a preparation failure, never an outcome-driven redraw.
    seeds = [derive("UGV-STUDY2-STRESS-FACTORIAL-CONFIRMATION-V1", "VALIDATION", i) for i in range(128)]
    need(len(set(seeds)) == 128 and not set(seeds) & prior, "Fresh seed collision")

    replay_seeds = previous["trial_seeds"]
    refs = {}
    jobs = []
    # Use the old stressed condition itself for the 12 historical replay checks.
    for scenario in SCENARIOS:
        for cell in ("A", "B"):
            for algorithm in ALGORITHMS:
                expected_job = {"phase":"extension", "scenario":scenario, "cell":cell, "algorithm":algorithm, "condition":"soc25_n150", "index":0}
                idx = previous["jobs"].index(expected_job)
                r = read(protect(old / "receipts" / f"{idx:04d}.json"))
                need(r["job"] == expected_job and r["protocol_sha256"] == sha(old / "protocol.json"), "Historical replay reference mismatch")
                for filename, expected in r["archive_checksums"].items():
                    protect(filename, expected)
                record = r["record"]
                need(record["trial_seed"] == replay_seeds[0], "Replay seed mismatch")
                summary = rows(Path(record["results_dir"]) / "run_summary.csv")[0]
                refs[str(len(jobs))] = {"record": record, "summary": summary}
                jobs.append({**expected_job, "phase":"replay"})
    for index in range(128):
        for scenario in SCENARIOS:
            for cell in CELLS:
                for algorithm in ALGORITHMS:
                    jobs.append({"phase":"extension", "scenario":scenario, "cell":cell, "algorithm":algorithm, "condition":"soc25_n150", "index":index})
    need(len(jobs) == 3852, "Wrong job count")

    # Hold the old campaigns' locks until preparation completes. This does not modify lock files.
    locks = []
    for lock in [old / "execution.lock", selection / "execution.lock", selection / "worker.lock"]:
        f = lock.open("rb"); fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); locks.append(f)
    for folder in ["inputs", "receipts", "logs"]:
        (BASE / folder).mkdir(exist_ok=False)
    copied = [Path(__file__).resolve(), BASE / "analysis_plan.json", BASE / "analyze.py"]
    for name in ("source_manifest.json", "validator_sensitivity.py"):
        src = protect(old / "inputs" / name, previous["fingerprints"]["inputs/" + name]); dst = BASE / "inputs" / name
        shutil.copy2(src, dst); copied.append(dst)
    manifest = read(BASE / "inputs/source_manifest.json")
    for scenario in SCENARIOS:
        directory = BASE / scenario; directory.mkdir(); (directory / "results").mkdir()
        for name in manifest["original_source_sha256"]:
            src = protect(old / scenario / name, previous["fingerprints"][scenario + "/" + name]); dst = directory / name
            shutil.copy2(src, dst); copied.append(dst)
    protocol = {"version":1, "cells":CELLS, "conditions":CONDITIONS, "jobs":jobs, "references":refs, "trial_seeds":seeds, "replay_seeds":replay_seeds, "seed_namespace":"UGV-STUDY2-STRESS-FACTORIAL-CONFIRMATION-V1", "earlier_seed_sources_checked":[str(p) for p in seed_sources], "distinct_prior_seeds_checked":len(prior), "arrival_window_s":1800, "max_sim_s":14400, "environment":environment(), "analysis_plan":read(BASE / "analysis_plan.json"), "protected_original_files":protected, "fingerprints":{str(p.relative_to(BASE)):sha(p) for p in copied}}
    need(all(sha(Path(path)) == value for path,value in protected.items()), "Original changed during preparation")
    durable(BASE / "protocol.json", protocol)
    durable(BASE / "protocol_checksum.json", {"sha256":sha(BASE / "protocol.json")})
    for f in locks: f.close()
    print("Prepared:", BASE)
    print("Protocol SHA256:", sha(BASE / "protocol.json"))
    print("Fresh seeds: 128; distinct prior seeds checked:", len(prior))
    print("12 replay checks + 3840 fresh runs; no simulations launched")

def checked():
    need(sys.flags.optimize == 0, "Do not disable Python assertions")
    need(
        sha(BASE / "protocol.json")
        == read(BASE / "protocol_checksum.json")["sha256"],
        "Protocol changed",
    )
    protocol = read(BASE / "protocol.json")
    need(environment() == protocol["environment"], "Environment changed")
    for path, value in protocol["fingerprints"].items():
        need(sha(BASE / path) == value, f"Changed input: {path}")
    for path, value in protocol["protected_original_files"].items():
        need(sha(path) == value, f"Changed original: {path}")
    return protocol

def worker(number):
    need(os.environ.get("UGV_STRESS_CONTROLLER_PID") == str(os.getppid()), "Worker must be launched by the locked controller")
    with (BASE / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _worker(number)

def _worker(number):
    protocol = checked()
    disk_guard()
    job = protocol["jobs"][number]
    cell = protocol["cells"][job["cell"]]
    condition = protocol["conditions"][job["condition"]]
    count, soc = condition["requests"], condition["soc"]
    seeds = (
        protocol["replay_seeds"]
        if job["phase"] == "replay"
        else protocol["trial_seeds"]
    )
    directory = BASE / job["scenario"]

    os.chdir(directory)
    sys.path.insert(0, str(directory))
    logging.disable(logging.INFO)
    sim = load("sensitivity_simulator", directory / "app.py")

    sim.TRIAL_SEEDS = seeds.copy()
    sim.initialise_benchmark()
    config = sim.EXPERIMENT_CONFIG["S4"]
    need(
        config["vehicles"] == 12 and config["requests"] == 100,
        "Unexpected base S4 configuration",
    )
    need(close(sim.ARRIVAL_WINDOW_S, 1800), "Arrival window changed")
    need(
        close(sim.BATTERY_CAPACITY_WH * sim.BATTERY_RESERVE_FRACTION, 1800),
        "Reserve changed",
    )
    sim.EXPERIMENT_CONFIG["S4"] = {
        **config,
        "requests": count,
        "initial_soc_range": [soc, soc],
    }
    ports = dict(zip(cell["sites"], cell["counts"]))
    sim.RESEARCH_CHARGER_PORT_COUNTS = ports.copy()
    sim.configure_research_depots(
        cell["sites"],
        [site for site in cell["sites"] for _ in range(4)],
    )
    need(
        sim._research_charger_port_mapping() == ports,
        "Port configuration mismatch",
    )

    result = sim.run_headless(
        "S4",
        job["algorithm"],
        job["index"],
        max_sim_s=protocol["max_sim_s"],
        flush_every=200,
        record_velocity=False,
    )
    need(
        result["status"] == "completed",
        "Simulation incomplete; campaign halted",
    )
    archive = Path(result["results_dir"]).resolve()
    need(
        archive.parent == (directory / "results").resolve(),
        "Unexpected archive location",
    )

    validator = load(
        "sensitivity_validator",
        BASE / "inputs/validator_sensitivity.py",
    )
    validator.ROOT = BASE
    validator.MANIFEST = BASE / "inputs/source_manifest.json"
    validator.EXPECTED_REQUESTS = count
    validator.EXPECTED_SOC = soc

    run = {
        "scenario_id": job["scenario"],
        "design_id": design_id(cell),
        "trial_index": job["index"],
        "trial_seed": seeds[job["index"]],
        "algorithm": job["algorithm"],
    }
    plan = {
        "trial_seeds": seeds,
        "designs": {
            run["design_id"]: {"sites": cell["sites"], "ports": ports}
        },
    }
    record = validator.validate_archive(archive, run, plan, sim=sim)

    # Confirm that the adapted validator still rejects incorrect conditions.
    if number == 0:
        for field, wrong in [
            ("EXPECTED_REQUESTS", 100),
            ("EXPECTED_SOC", 0.50),
        ]:
            right = getattr(validator, field)
            setattr(validator, field, wrong)
            try:
                try:
                    validator.validate_archive(archive, run, plan, sim=sim)
                except AssertionError:
                    pass
                else:
                    raise RuntimeError(
                        "Validator failed to reject wrong " + field
                    )
            finally:
                setattr(validator, field, right)

    summary = rows(archive / "run_summary.csv")[0]
    need(
        int(summary["completed_requests"]) == record["completed_requests"],
        "Completed accounting mismatch",
    )
    need(
        int(summary["uncompleted_requests"]) == record["unserved_requests"],
        "Unserved accounting mismatch",
    )
    need(
        record["completed_requests"] + record["unserved_requests"] == count,
        "Request total mismatch",
    )
    need(
        close(summary["initial_soc_low"], soc)
        and close(summary["initial_soc_high"], soc),
        "SOC summary mismatch",
    )

    duration = float(summary["simulation_duration_s"])
    downtime = float(summary["total_low_energy_shutdown_time_s"])
    need(math.isfinite(duration) and duration > 0, "Invalid duration")
    need(
        math.isfinite(downtime) and 0 <= downtime <= 12 * duration + 1e-5,
        "Invalid shutdown time",
    )

    if job["phase"] == "replay":
        reference = protocol["references"][str(number)]
        need(
            record["canonical_sha256"]
            == reference["record"]["canonical_sha256"],
            "Replay workload mismatch",
        )
        for field in [
            "completed_requests", "unserved_requests", "waiting_s",
            "queued_vehicle_seconds", "shutdown_events",
            "recovery_events", "shutdown_at_end", "parked_load_shed_Wh",
        ]:
            need(
                close(record[field], reference["record"][field]),
                "Replay mismatch: " + field,
            )
        for field in [
            "simulation_duration_s", "total_low_energy_shutdown_time_s",
            "total_distance_km", "total_energy_consumed_Wh",
            "total_energy_charged_Wh", "minimum_fleet_SOC_Wh",
        ]:
            need(
                close(summary[field], reference["summary"][field]),
                "Replay summary mismatch: " + field,
            )

    record.update({
        "requests": count,
        "initial_soc": soc,
        "unserved_per_100": 100 * record["unserved_requests"] / count,
        "queue_vehicle_s_per_100_requests":
            100 * record["queued_vehicle_seconds"] / count,
        "duration_s": duration,
        "shutdown_vehicle_s": downtime,
        "shutdown_fleet_time_percent": 100 * downtime / (12 * duration),
        "terminal_shutdown_percent": 100 * record["shutdown_at_end"] / 12,
    })

    need(all(p.is_file() and not p.is_symlink() for p in archive.iterdir()), "Unexpected archive content")
    names = sorted(p.name for p in archive.iterdir())
    receipt = {
        "job_number": number,
        "job": job,
        "protocol_sha256": sha(BASE / "protocol.json"),
        "record": record,
        "archive_checksums": {
            str(archive / name): sha(archive / name)
            for name in names
        },
    }
    durable(BASE / "receipts" / f"{number:04d}.json", receipt)

def accept(path, protocol, matched):
    receipt = read(path)
    number = receipt["job_number"]
    need(
        type(number) is int and 0 <= number < len(protocol["jobs"]),
        "Invalid receipt job number",
    )
    need(path.name == f"{number:04d}.json", "Receipt filename mismatch")
    need(
        receipt["job"] == protocol["jobs"][number],
        "Receipt job mismatch",
    )
    need(
        receipt["protocol_sha256"] == sha(BASE / "protocol.json"),
        "Receipt protocol mismatch",
    )

    job, record = receipt["job"], receipt["record"]
    directory = (BASE / job["scenario"] / "results").resolve()
    archive = Path(record["results_dir"]).resolve()
    need(archive.parent == directory, "Receipt archive location mismatch")

    required = {
        "headless_status.json", "run_settings.json", "run_summary.csv",
        "canonical_requests.csv", "vehicle_results.csv",
        "request_results.csv", "charging_port_stats.json",
    }
    required.add(
        read(archive / "run_settings.json")["backend_source"]["snapshot_filename"]
    )
    need(
        {str(archive / name) for name in required} <= set(receipt["archive_checksums"])
        == {str(p) for p in archive.iterdir()},
        "Incomplete archive checksums",
    )

    condition = protocol["conditions"][job["condition"]]
    need(
        record["requests"] == condition["requests"]
        and close(record["initial_soc"], condition["soc"]),
        "Receipt condition mismatch",
    )
    need(
        record["scenario_id"] == job["scenario"]
        and record["algorithm"] == job["algorithm"]
        and record["trial_index"] == job["index"]
        and record["design_id"] == design_id(protocol["cells"][job["cell"]]),
        "Receipt record identity mismatch",
    )
    need(
        record["canonical_sha256"]
        == receipt["archive_checksums"][str(archive / "canonical_requests.csv")],
        "Receipt canonical checksum mismatch",
    )

    for name, value in receipt["archive_checksums"].items():
        need(
            Path(name).resolve().parent == archive,
            "Checksum path outside archive",
        )
        need(sha(name) == value, "Archive checksum mismatch: " + name)

    seed_pool = (
        protocol["replay_seeds"]
        if job["phase"] == "replay"
        else protocol["trial_seeds"]
    )
    expected_seed = seed_pool[job["index"]]
    need(record["trial_seed"] == expected_seed, "Receipt seed mismatch")

    # Match workloads across SOC, designs and dispatch policies.
    # Different request counts have different canonical workloads.
    key = (job["scenario"], record["requests"], expected_seed)
    if key in matched:
        need(
            matched[key] == record["canonical_sha256"],
            "Unmatched demand across SOC/design/dispatch",
        )
    matched[key] = record["canonical_sha256"]
    return number

def batch(limit):
    need(limit >= 0, "Limit must be nonnegative")
    with ExitStack() as stack:
        lock = stack.enter_context((BASE / "execution.lock").open("a"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another batch is running")

        protocol = checked()
        with (BASE / "worker.lock").open("a") as worker_lock:
            fcntl.flock(worker_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Refuse to run alongside either of the already completed campaigns.
        root = Path("/home/sara/ugv-depot-hotspot-q1/revisions")
        for p in [root / "soc_demand_sensitivity_P6mb32/execution.lock", root / "q1_strengthening_RsCD7Y/selection_replication_lvOhKV/execution.lock", root / "q1_strengthening_RsCD7Y/selection_replication_lvOhKV/worker.lock"]:
            f = stack.enter_context(p.open("rb")); fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        matched = {}
        done = set()
        print("Verifying saved receipts...", flush=True)

        for path in sorted((BASE / "receipts").glob("*.json")):
            number = accept(path, protocol, matched)
            need(number not in done, "Duplicate receipt")
            done.add(number)

        # Never automatically rerun an orphaned raw result after interruption.
        accepted_dirs = {Path(read(BASE / "receipts" / f"{n:04d}.json")["record"]["results_dir"]).resolve() for n in done}
        existing_dirs = {p.resolve() for scenario in SCENARIOS for p in (BASE / scenario / "results").iterdir()}
        need(accepted_dirs == existing_dirs, "Unreceipted or missing raw output; audit and preserve evidence before any resume")
        for log in (BASE / "logs").glob("job_*.log"):
            need(int(log.name.split("_")[1]) in done, "Unreceipted attempt log; audit before any resume")
        if len(done) < 12: need(limit <= 12-len(done), "Replay gate: run only remaining historical replays")
        elif len(done) < 42: need(limit <= 42-len(done), "Smoke gate: run only remaining first complete fresh seed")
        start = time.monotonic()
        completed = 0

        for number, job in enumerate(protocol["jobs"]):
            if number in done:
                continue
            if completed >= limit:
                break

            disk_guard()
            print(
                f"Running {number + 1}/{len(protocol['jobs'])}: {job}",
                flush=True,
            )
            fd, logfile = tempfile.mkstemp(
                prefix=f"job_{number:04d}_",
                suffix=".log",
                dir=BASE / "logs",
            )
            with os.fdopen(fd, "w") as log:
                result = subprocess.run(
                    [
                        sys.executable, "-u", "-B",
                        str(BASE / "runner.py"),
                        "--worker", str(number),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "UGV_STRESS_CONTROLLER_PID": str(os.getpid())},
                )

            if result.returncode:
                os.sync()
                print(Path(logfile).read_text()[-6000:], flush=True)
                raise RuntimeError(
                    f"Job stopped. Log: {logfile}. "
                    "Preserve files; do not delete or skip this job."
                )

            path = BASE / "receipts" / f"{number:04d}.json"
            accept(path, protocol, matched)
            done.add(number)
            completed += 1
            os.sync()
            print(
                "  PASS: archive validated; available matched workloads agree.",
                flush=True,
            )

        checked()
        os.sync()
        replay = sum(
            protocol["jobs"][number]["phase"] == "replay"
            for number in done
        )
        print("\nBATCH COMPLETE")
        print("Replay checks:", replay, "/ 12")
        print("Extension runs:", len(done) - replay, "/ 3840")
        print("New jobs this batch:", completed)
        print("Batch wall seconds:", round(time.monotonic() - start, 2))
        print("Experiment folder:", BASE)
        if len(done) == 3852:
            final = {"protocol_sha256":sha(BASE / "protocol.json"), "completed_runs":3852, "receipt_hashes":{f"{i:04d}.json":sha(BASE / "receipts" / f"{i:04d}.json") for i in sorted(done)}}
            complete = BASE / "completion_receipt.json"
            if complete.exists(): need(read(complete) == final, "Completion receipt mismatch")
            else: durable(complete, final)
            print("ALL NEW CAMPAIGN RUNS COMPLETE")
        print(
            "Original input fingerprints unchanged. "
            "Completed runs will be reused."
        )

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare")
    group.add_argument("--worker", type=int)
    group.add_argument("--limit", type=int)
    args = parser.parse_args()

    if args.prepare is not None:
        prepare(args.prepare)
    elif args.worker is not None:
        worker(args.worker)
    else:
        batch(args.limit)
