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
import energy_model as em
import placement as d
BASE = Path(__file__).resolve().parent
SCENARIOS = ["nominal", "academic", "hostel"]
ALGORITHMS = ["greedy", "hungarian"]

CELLS = d.CELLS
CONDITIONS = d.CONDITIONS
TOTAL = 3084
REPLAY = 12
SMOKE = 36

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
    return d.design_id(cell)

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
    from prepare_w3 import prepare_candidate
    prepare_candidate(root)

def checked(full=True):
    need(sys.flags.optimize == 0, "Do not disable Python assertions")
    need(
        sha(BASE / "protocol.json")
        == read(BASE / "protocol_checksum.json")["sha256"],
        "Protocol changed",
    )
    protocol = read(BASE / "protocol.json")
    replay, fresh = d.jobs()
    need(protocol["jobs"] == replay + fresh and protocol["trial_seeds"] == d.seed_candidates(), "Schedule/seed mismatch")
    need(protocol['cells']==CELLS and protocol['conditions']==CONDITIONS and protocol['models']=={'E0':em.expected_parameters('E0')},'Design changed')
    need(protocol['analysis_plan']==read(BASE/'analysis_plan.json'),'Analysis plan mismatch')
    need(environment() == protocol["environment"], "Environment changed")
    for path, value in protocol["fingerprints"].items():
        need(sha(BASE / path) == value, f"Changed input: {path}")
    if full:
        for path, value in protocol["protected_original_files"].items():
            need(sha(path) == value, f"Changed original: {path}")
    return protocol

def approval(protocol):
    digest = sha(BASE / "protocol.json")
    need(os.environ.get("UGV_W3_APPROVED_SHA256") == digest, "Run requires explicitly approved protocol hash")
    test = read(BASE / "vm_test_receipt.json")
    need(test["protocol_sha256"] == digest and test["status"] == "PASS", "VM test gate missing or mismatched")


def worker(number):
    need(os.environ.get("UGV_W3_CONTROLLER_PID") == str(os.getppid()), "Worker must be launched by the locked controller")
    with (BASE / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _worker(number)

def _worker(number):
    protocol = checked(full=False)
    approval(protocol)
    disk_guard()
    job = protocol["jobs"][number]
    cell = protocol["cells"][job["cell"]]
    condition = protocol["conditions"][job["condition"]]
    count, soc = condition["requests"], condition["soc"]
    seeds = (
        protocol["replay_seed_pools"][job["condition"]]
        if job["phase"] == "replay"
        else protocol["trial_seeds"]
    )
    directory = BASE / job["scenario"]

    os.chdir(directory)
    sys.path.insert(0, str(directory))
    logging.disable(logging.INFO)
    sim = load("sensitivity_simulator", directory / "app.py")

    em.configure_energy(sim, job["model"])
    sim.RESEARCH_CHARGING_QUEUE_POLICY=cell['policy']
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
        d.initial_ids(cell),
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
        BASE / "validator_w3.py",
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
            run["design_id"]: {"sites": cell["sites"], "ports": ports, "fleet":cell['fleet']}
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

    metadata = em.verified_model_metadata(archive / "run_settings.json", job)
    placement_metadata = d.verify_placement(read(archive/'run_settings.json'), rows(archive/'vehicle_results.csv'), cell)
    allocator=Path(sys.modules['charging_port_allocator'].__file__).resolve()
    need(allocator==directory/'charging_port_allocator.py' and sha(allocator)==sha(BASE/'charging_port_allocator.py'),'Wrong imported allocator')
    policy_metadata=d.verify_policy(read(archive/'run_settings.json'),read(archive/'charging_port_stats.json'),cell,sha(BASE/'charging_port_allocator.py'))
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

    record.update(extra_metrics(archive, summary))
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
        "model_metadata": metadata,
        "placement_metadata": placement_metadata,
        "policy_metadata": policy_metadata,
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
        "request_results.csv", "charging_port_stats.json", "charging_events.csv",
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

    need(receipt["model_metadata"] == em.verified_model_metadata(archive / "run_settings.json", job), "Model receipt mismatch")
    summary = rows(archive / "run_summary.csv")[0]
    for k,v in extra_metrics(archive, summary).items():
        need(close(record[k], v), "Derived metric mismatch: " + k)
    seed_pool = (
        protocol["replay_seed_pools"][job["condition"]]
        if job["phase"] == "replay"
        else protocol["trial_seeds"]
    )
    expected_seed = seed_pool[job["index"]]
    need(record["trial_seed"] == expected_seed, "Receipt seed mismatch")
    # Reproduce the validator's scientific record directly from archived files,
    # not from receipt assertions. No simulator import here.
    validator = load("w3_accept_validator", BASE / "validator_w3.py")
    validator.ROOT = BASE; validator.MANIFEST = BASE / "inputs/source_manifest.json"
    validator.EXPECTED_REQUESTS = condition["requests"]; validator.EXPECTED_SOC = condition["soc"]
    cell = protocol["cells"][job["cell"]]
    identity = {k:record[k] for k in ("scenario_id","design_id","trial_index","trial_seed","algorithm")}
    plan = {"trial_seeds":seed_pool,"designs":{record["design_id"]:{"sites":cell["sites"],"ports":dict(zip(cell["sites"],cell["counts"])),"fleet":cell['fleet']}}}
    audited = validator.validate_archive(archive,identity,plan,sim=None)
    need(receipt['placement_metadata']==d.verify_placement(read(archive/'run_settings.json'),rows(archive/'vehicle_results.csv'),cell),'Placement receipt mismatch')
    need(receipt['policy_metadata']==d.verify_policy(read(archive/'run_settings.json'),read(archive/'charging_port_stats.json'),cell,sha(BASE/'charging_port_allocator.py')),'Policy receipt mismatch')
    for k,v in audited.items():
        need(close(record[k],v) if isinstance(v,float) else record[k]==v, "Receipt/archive record mismatch: "+k)
    duration=float(summary["simulation_duration_s"]); downtime=float(summary["total_low_energy_shutdown_time_s"])
    need(duration>0 and 0<=downtime<=12*duration+1e-5,"Invalid duration/shutdown")
    for k,v in {"duration_s":duration,"shutdown_vehicle_s":downtime,"shutdown_fleet_time_percent":100*downtime/(12*duration),"terminal_shutdown_percent":100*record["shutdown_at_end"]/12,"unserved_per_100":100*record["unserved_requests"]/condition["requests"],"queue_vehicle_s_per_100_requests":100*record["queued_vehicle_seconds"]/condition["requests"]}.items():
        need(close(record[k],v),"Derived outcome mismatch: "+k)
    if job["phase"]=="replay":
        reference=protocol["references"][str(number)]
        em.check_parity(record,summary,reference["record"],reference["summary"])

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

def extra_metrics(archive, summary):
    vehicles = rows(archive / "vehicle_results.csv")
    out = {k: float(summary[k]) for k in ("total_distance_km","total_energy_consumed_Wh","total_energy_charged_Wh","total_grid_import_Wh","minimum_fleet_SOC_Wh")}
    out["productive_distance_km"] = sum(float(v["productive_distance_km"]) for v in vehicles)
    charging = [v for v in rows(archive / "charging_events.csv") if float(v["energy_charged_Wh"]) > 0]
    out["positive_charge_sessions"] = len(charging)
    out["positive_charge_sessions_endpoint_above_80pct"] = sum(max(float(v["vehicle_SOC_before_Wh"]),float(v["vehicle_SOC_after_Wh"]))>7200+1e-6 for v in charging)
    queues=read(archive/'charging_port_stats.json')['charging_queue_statistics']['queued_vehicle_seconds']
    for site in d.SITES:
        out[f'{site}_queue_vehicle_s_per_100_requests']=100*float(queues[site])/150
        out[f'{site}_home_cohort_completed']=sum(int(v['completed_requests']) for v in vehicles if v['home_depot_id']==site)
    need(all(math.isfinite(v) and v >= 0 for v in out.values()), "Invalid operational metric")
    return out


def batch(limit):
    need(limit >= 0, "Limit must be nonnegative")
    with ExitStack() as stack:
        lock = stack.enter_context((BASE / "execution.lock").open("a"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another batch is running")

        protocol = checked()
        approval(protocol)
        with (BASE / "worker.lock").open("a") as worker_lock:
            fcntl.flock(worker_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Refuse to run alongside either of the already completed campaigns.
        from prepare_w3 import campaign_inputs
        current_locks,_=campaign_inputs(BASE.parent,BASE)
        # Operational safety includes newly prepared campaigns as well as the frozen predecessors.
        for p in sorted(set(current_locks+list(map(Path,protocol['prior_locks'])))):
            f = stack.enter_context(p.open("rb")); fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # W1 is allowed to run during preparation only, not during execution.
        w1=BASE.parent/'w1_energy_sensitivity_v1'
        completion=read(w1/'completion_receipt.json')
        need(completion['protocol_sha256']==d.W1_SHA and completion['completed_runs']==9264 and len(completion['receipt_hashes'])==9264 and len(list((w1/'receipts').glob('*.json')))==9264,'W1 not complete')
        w2=BASE.parent/'w2_vehicle_placement_v1'; completion=read(w2/'completion_receipt.json')
        need(completion['protocol_sha256']==d.W2_SHA and completion['completed_runs']==3084 and len(completion['receipt_hashes'])==3084 and len(list((w2/'receipts').glob('*.json')))==3084,'W2 not complete')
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
        need(len(accepted_dirs)==len(done) and accepted_dirs == existing_dirs, "Duplicate, unreceipted or missing raw output; audit and preserve evidence before any resume")
        for log in (BASE / "logs").glob("job_*.log"):
            need(int(log.name.split("_")[1]) in done, "Unreceipted attempt log; audit before any resume")
        need(done == set(range(len(done))), "Receipts must form an uninterrupted prefix")
        if len(done) < REPLAY: need(limit <= REPLAY-len(done), "Replay gate: run only remaining historical replays")
        elif len(done) < SMOKE: need(limit <= SMOKE-len(done), "Smoke gate: run only remaining first complete fresh seed")
        else:
            # Projection based on complete accepted first fresh block, plus 25% buffer.
            used = sum(sum(p.stat().st_size for p in Path(read(BASE / "receipts" / f"{i:04d}.json")["record"]["results_dir"]).iterdir()) for i in range(REPLAY, SMOKE))
            need(shutil.disk_usage(BASE).free >= 5*1024**3 + 1.25*(used/(SMOKE-REPLAY))*(TOTAL-len(done)), "Insufficient projected storage; preserve all evidence")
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
                    env={**os.environ, "UGV_W3_CONTROLLER_PID": str(os.getpid())},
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
        print("Replay checks:", replay, "/", REPLAY)
        print("Extension runs:", len(done) - replay, "/", TOTAL-REPLAY)
        print("New jobs this batch:", completed)
        print("Batch wall seconds:", round(time.monotonic() - start, 2))
        print("Experiment folder:", BASE)
        if len(done) == TOTAL:
            final = {"protocol_sha256":sha(BASE / "protocol.json"), "completed_runs":TOTAL, "receipt_hashes":{f"{i:04d}.json":sha(BASE / "receipts" / f"{i:04d}.json") for i in sorted(done)}}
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
    group.add_argument("--vm-self-test", action="store_true")
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--design-check", action="store_true")
    parser.add_argument("--approved-sha256")
    args = parser.parse_args()

    if args.prepare is not None:
        prepare(args.prepare)
    elif args.worker is not None:
        worker(args.worker)
    elif args.vm_self_test:
        from test_w3 import vm_self_test
        vm_self_test()
    elif args.self_test:
        from test_w3 import offline_self_test
        offline_self_test()
    elif args.design_check:
        print({"replays":len(d.jobs()[0]),"fresh":len(d.jobs()[1]),"total":TOTAL})
    else:
        need(args.approved_sha256 is not None, "No approval hash supplied")
        os.environ["UGV_W3_APPROVED_SHA256"] = args.approved_sha256
        batch(args.limit)
