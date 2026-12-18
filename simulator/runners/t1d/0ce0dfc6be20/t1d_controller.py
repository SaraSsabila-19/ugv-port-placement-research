
import argparse
import csv
import fcntl
import hashlib
import importlib.util
import importlib.metadata
import json
import math
import os
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

from collections import deque
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent

FREEZE_TEXT = (
    "I approve freezing W8-T1D protocol v0.2 with the "
    "v0.2.1 amendments, verified implementation and fixed registry. "
    "This approval does not authorise simulation execution."
)

TECH_TEXT = (
    "I approve the 96 technical W8-T1D executions only: "
    "B1, B2 and the remaining directed pilot jobs. "
    "Production remains prohibited."
)

PRODUCTION_TEXT = (
    "I approve the fixed 1536-job W8-T1D production release "
    "after successful technical gates. No retries, exclusions, "
    "interim analysis or outcome-dependent changes."
)

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def read(p):
    return json.loads(Path(p).read_text())

def verify(p, expected):
    p = Path(p)
    need(
        p.is_file() and not p.is_symlink()
        and sha(p) == expected,
        "Fingerprint mismatch: " + str(p)
    )

def fsdir(p):
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def durable(p, obj):
    p = Path(p)
    need(not p.exists(), "Output already exists: " + str(p))

    with p.open("x") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())

    fsdir(p.parent)

def load(name, p, expected):
    verify(p, expected)
    spec = importlib.util.spec_from_file_location(name, p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

def approval(path, expected):
    need(
        path.is_file() and not path.is_symlink(),
        "Explicit approval missing: " + str(path)
    )
    need(read(path) == expected, "Approval scope mismatch")
    return sha(path)

def approvals(scope, release_hash, root):
    freeze = approval(
        HERE / "FREEZE_APPROVAL.json",
        {
            "release_sha256": release_hash,
            "approval_text": FREEZE_TEXT,
            "protocol_frozen": True,
            "simulation_authorised": False
        }
    )

    technical = approval(
        HERE / "TECHNICAL_APPROVAL.json",
        {
            "release_sha256": release_hash,
            "freeze_approval_sha256": freeze,
            "approval_text": TECH_TEXT,
            "technical_jobs": 96,
            "production_authorised": False
        }
    )

    if scope == "technical":
        return technical

    need(scope == "production", "Unknown execution scope")

    report = root / "TECHNICAL_COMPLETE.json"
    need(report.is_file(), "Technical gate report missing")

    r = read(report)

    need(
        r["status"] == "TECHNICAL_GATES_PASS"
        and r["release_sha256"] == release_hash
        and r["technical_approval_sha256"] == technical
        and r["technical_executions"] == 96
        and r["pilot_jobs"] == 48
        and r["B1_passed"] == 24
        and r["B2_passed"] == 24
        and r["B3_passed"] == 24
        and r["B5_passed"] == 48
        and r["B6_directed_passed"] == 24
        and r["projected_production_cpu_hours"] <= 24
        and r["max_pilot_wall_s"] <= 180
        and r["production_executions"] == 0,
        "Technical acceptance incomplete"
    )

    return approval(
        HERE / "PRODUCTION_APPROVAL.json",
        {
            "release_sha256": release_hash,
            "technical_report_sha256": sha(report),
            "approval_text": PRODUCTION_TEXT,
            "production_jobs": 1536,
            "production_authorised": True
        }
    )

def gate(root, launch=False):
    free = shutil.disk_usage(root).free

    need(
        free >= (10_000_000_000 if launch else 5_000_000_000),
        "Storage threshold"
    )

    mem = Path("/proc/meminfo").read_text().splitlines()
    available = next(
        int(s.split()[1]) * 1024
        for s in mem if s.startswith("MemAvailable:")
    )

    need(available >= 768 * 1024**2, "Available RAM threshold")

def canonical(b):
    if b["phase"] == "backward_compatibility":
        verify(b["archived_archive"], b["archived_archive_sha256"])
        with zipfile.ZipFile(b["archived_archive"]) as z:
            raw = z.read(b["canonical_archive_member"])
    else:
        raw = Path(b["canonical_workload"]).read_bytes()

    need(digest(raw) == b["canonical_sha256"], "Canonical hash")
    return raw

def identity(b, relhash, planhash, scope, policy, raw_hash):
    approved = scope == "production"

    return {
        "job": b["job"],
        "canonical_sha256": b["canonical_sha256"],
        "release_sha256": relhash,
        "plan_sha256": planhash,
        "registered_seed_index": b["job"]["seed_index"],
        "local_trial_index": 0,
        "technical_only": not approved,
        "confirmatory_authorised": approved,
        "excluded_from_inference": not approved,
        "policy_sha256": policy,
        "original_app_sha256": raw_hash,
        "guarded_app_sha256": b["engine_sha256"],
        "routing": b["routing"],
        "engine_sha256": b["engine_sha256"],
        "graph_sha256": b["graph_sha256"]
    }

def archive_members(path, manifest):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()

        need(
            len(names) == len(set(names))
            and set(names) == set(manifest),
            "Archive membership mismatch"
        )

        files = {}

        for name in names:
            p = PurePosixPath(name)

            need(
                not p.is_absolute()
                and ".." not in p.parts
                and "\\" not in name,
                "Unsafe archive member"
            )

            raw = z.read(name)
            need(digest(raw) == manifest[name], "Archive member drift")
            files[name] = raw

    return files

def compress(raw, target):
    manifest = {}

    for p in sorted(raw.rglob("*")):
        need(not p.is_symlink(), "Unexpected symlink")
        if p.is_file():
            manifest[p.relative_to(raw).as_posix()] = sha(p)

    need("controller_receipt.json" not in manifest, "Nested receipt")

    with zipfile.ZipFile(
        target, "x",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6
    ) as z:
        for name in manifest:
            z.write(raw / name, name)

    archive_members(target, manifest)

    with target.open("rb") as f:
        os.fsync(f.fileno())

    fsdir(target.parent)
    return manifest

def pair_key(b):
    r = b["registry"]

    return (
        r["seed"], r["fleet_id"], r["port_id"],
        r["scenario"], r["algorithm"]
    )

def context(files, ident, b, operating_system, cmp):
    return {
        "job_id": b["job"]["id"],
        "scenario": b["job"]["scenario"],
        "canonical_sha256": b["canonical_sha256"],
        "engine_sha256": b["engine_sha256"],
        "engine_size": Path(b["engine"]).stat().st_size,
        "operating_system": operating_system,
        "identity": ident
    }

def read_commit(root, eid, expected_hash=None):
    folder = root / "commits" / eid

    need(
        folder.is_dir() and not folder.is_symlink()
        and {p.name for p in folder.iterdir()}
        == {"archive.zip", "controller_receipt.json"},
        "Invalid commit folder: " + eid
    )

    rp = folder / "controller_receipt.json"

    if expected_hash is not None:
        verify(rp, expected_hash)

    rec = read(rp)

    need(
        rec["execution_id"] == eid
        and rec["archive_validated"] is True,
        "Commit receipt identity"
    )

    zp = folder / "archive.zip"
    verify(zp, rec["archive_sha256"])

    return rec, zp

def technical_receipts(root, report, expected_ids):
    hashes = report["receipt_sha256"]

    need(
        set(hashes) == set(expected_ids)
        and len(hashes) == 96,
        "Technical receipt coverage"
    )

    for eid, expected in hashes.items():
        read_commit(root, eid, expected)


def environment_snapshot():
    packages = sorted(
        [
            [d.metadata["Name"], d.version]
            for d in importlib.metadata.distributions()
            if d.metadata.get("Name")
        ],
        key=lambda x: (x[0].lower(), x[1])
    )

    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable": str(Path(sys.executable).resolve()),
        "operating_system": platform.platform(),
        "packages": packages
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scope",
        choices=("technical", "production"),
        required=True
    )
    parser.add_argument("--release-sha256", required=True)
    parser.add_argument("--child-id")
    parser.add_argument("--stage")
    args = parser.parse_args()

    release_path = HERE / "T1D_RELEASE_CANDIDATE.json"
    verify(release_path, args.release_sha256)
    rel = read(release_path)

    need(
        sha(Path(__file__)) == rel["controller_sha256"],
        "Controller fingerprint mismatch"
    )

    root = Path(rel["campaign_root"])

    need(
        root == HERE / "campaign",
        "Unsafe campaign directory"
    )

    # Approval checks happen before any simulation-module
    # import or campaign creation.
    approval_hash = approvals(
        args.scope, args.release_sha256, root
    )

    for p, expected in rel["protected_input_sha256"].items():
        verify(p, expected)

    verify(
        rel["environment_lock"],
        rel["environment_lock_sha256"]
    )

    need(
        environment_snapshot() == read(rel["environment_lock"]),
        "Frozen software environment changed"
    )

    verify(
        rel["historical_validator"],
        rel["historical_validator_sha256"]
    )

    verify(
        rel["final_seed_audit"],
        rel["final_seed_audit_sha256"]
    )

    c = read(rel["contract"])
    plan = read(rel["plan"])
    jobs = {b["execution_id"]: b for b in c["job_bindings"]}

    need(len(jobs) == 1632, "Registry count")

    stages = plan["stages"]

    technical_stages = (
        "B1_historical_replays",
        "B2_frozen_engine_identity",
        "B2_undirected_pilot",
        "remaining_directed_pilot"
    )

    technical_ids = [
        eid for s in technical_stages for eid in stages[s]
    ]

    need(
        len(technical_ids) == len(set(technical_ids)) == 96,
        "Technical job accounting"
    )

    scope_stages = (
        technical_stages
        if args.scope == "technical"
        else ("confirmatory",)
    )

    modules = c["original_modules"]

    for path in reversed(sorted({
        str(Path(e["path"]).parent)
        for e in modules.values()
    })):
        sys.path.insert(0, path)

    old_release = read(c["original_release"])

    a = SimpleNamespace(
        **{k: Path(v) for k,v in old_release["paths"].items()}
    )

    a.engine_hashes = {
        b["engine_sha256"] for b in jobs.values()
    }

    a.w2_protocol_sha256 = rel["w2_protocol_sha256"]

    worker = load(
        "t1d_release_worker",
        rel["worker"], rel["worker_sha256"]
    )

    adapter = load(
        "t1d_validation_adapter",
        rel["adapter"], rel["adapter_sha256"]
    )

    a.auditor = load(
        "t1d_direction_audit",
        rel["auditor"], rel["auditor_sha256"]
    )

    cmp = load(
        "t1d_replay_compare",
        rel["comparator"], rel["comparator_sha256"]
    )

    for name, entry in modules.items():
        if name in sys.modules:
            verify(sys.modules[name].__file__, entry["sha256"])

    i = worker.i
    history = i.h.historical_bytes(a.historical)

    allow = read(rel["allowlist"])

    def ident(b):
        return identity(
            b, args.release_sha256,
            rel["plan_sha256"], args.scope,
            worker.POLICY, worker.w.RAW
        )

    if args.child_id is not None:
        eid = args.child_id
        b = jobs[eid]

        need(
            args.stage in scope_stages
            and eid in stages[args.stage],
            "Child outside authorised stage"
        )

        fd = int(os.environ["T1D_LOCK_FD"])

        attempt = root / "attempts" / eid
        raw = attempt / "raw"

        def authorise_child(binding, out, expected_identity):
            need(
                os.environ.get("T1D_PARENT_PID") == str(os.getppid())
                and os.environ.get("T1D_RELEASE")
                    == args.release_sha256
                and os.environ.get("T1D_STAGE") == args.stage,
                "Controller-only worker"
            )

            need(
                os.fstat(fd).st_ino
                == (root / "controller.lock").stat().st_ino,
                "Invalid controller lock"
            )

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

            need(
                read(root / "active_stage.json") == {
                    "scope": args.scope,
                    "stage": args.stage,
                    "release_sha256": args.release_sha256,
                    "approval_sha256": approval_hash
                },
                "Stage authority mismatch"
            )

            need(
                approvals(args.scope, args.release_sha256, root)
                == approval_hash,
                "Approval changed"
            )

            need(
                expected_identity == ident(b)
                and read(raw / "attempt.json") == {
                    "identity": ident(b), "binding": b
                }
                and out == raw / "runtime",
                "Child attempt identity mismatch"
            )

            original = dict(binding)
            original.pop("canonical_workload", None)

            registered = dict(b)
            registered.pop("canonical_workload", None)

            need(original == registered, "Child binding mismatch")

        a.authorise_child = authorise_child

        # Validate authority before materializing replay inputs.
        authorise_child(b, raw / "runtime", ident(b))

        local = dict(b)

        if b["phase"] == "backward_compatibility":
            path = attempt / "bound_replay.csv"
            path.write_bytes(canonical(b))
            local["canonical_workload"] = str(path)

        worker.worker(
            a, None, history, local,
            raw / "runtime", ident(b)
        )

        usage = resource.getrusage(resource.RUSAGE_SELF)

        durable(attempt / "child_usage.json", {
            "cpu_s": usage.ru_utime + usage.ru_stime,
            "peak_rss_KiB": usage.ru_maxrss,
            "execution_id": eid
        })

        return

    need(args.stage is None, "Stage selection is controller-only")

    gate(HERE, launch=True)

    need(
        len(os.sched_getaffinity(0)) >= 6,
        "At least six available logical CPUs required"
    )

    root.mkdir(exist_ok=True)

    need(not root.is_symlink(), "Unsafe campaign root")

    for sub in ("attempts", "commits"):
        (root / sub).mkdir(exist_ok=True)
        need(not (root / sub).is_symlink(), "Unsafe subdirectory")

    need(not (root / "FAILED.json").exists(), "Failed release preserved")
    need(not list((root / "attempts").iterdir()), "Unresolved attempts")

    lock_path = root / "controller.lock"
    need(not lock_path.is_symlink(), "Unsafe lock path")

    with lock_path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        existing = {p.name for p in (root / "commits").iterdir()}

        if args.scope == "technical":
            need(not existing, "Technical launch must be fresh")
        else:
            need(existing == set(technical_ids), "Production launch scope")
            technical_receipts(
                root, read(root / "TECHNICAL_COMPLETE.json"),
                technical_ids
            )

        launch_marker = root / (args.scope + "_LAUNCH.json")

        durable(launch_marker, {
            "release_sha256": args.release_sha256,
            "approval_sha256": approval_hash,
            "scope": args.scope
        })

        active = {}
        records = {}

        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "BLIS_NUM_THREADS": "1"
        }

        def archive_data(eid):
            rec, zp = read_commit(root, eid)
            return rec, archive_members(zp, rec["file_manifest"])

        def compare_pair(lb, rb, lrec, rrec, lf, rf):
            lc = context(
                lf, lrec["run_identity"], lb,
                lrec["operating_system"], cmp
            )
            rc = context(
                rf, rrec["run_identity"], rb,
                platform.platform(), cmp
            )

            need(cmp.compare(lf, rf, lc, rc, allow),
                 "Replay comparison failed")

        def finish(eid, b, attempt, elapsed):
            raw = attempt / "raw"
            expected = canonical(b)

            validated = adapter.validate_raw(
                i, history, raw, b["job"], ident(b),
                expected, b["engine_sha256"]
            )

            report = read(raw / "runtime/technical_report.json")
            usage = read(attempt / "child_usage.json")

            need(
                usage["execution_id"] == eid
                and math.isfinite(usage["cpu_s"])
                and usage["cpu_s"] > 0,
                "Invalid resource record"
            )

            folder = (
                raw / "runtime" / b["job"]["scenario"]
                / "results" / b["job"]["id"]
            )

            settings = read(folder / "run_settings.json")

            need(
                settings["environment"]["operating_system"]
                == rel["operating_system"],
                "Execution environment changed"
            )

            router = a.auditor.DirectionAuditor.from_graphml(
                a.w2 / b["job"]["scenario"] / "utp_graph.graphml",
                b["graph_sha256"]
            )

            direction, frequencies = router.audit_leg_csv(
                (folder / "leg_execution_events.csv").read_bytes(),
                b["job"]["id"], b["routing"]
            )

            need(direction == report["direction_audit"],
                 "Independent direction audit disagreement")

            routing = report["routing_record"]

            need(
                routing["routing_mode"] == b["routing"]
                and routing["graph_sha256"] == b["graph_sha256"],
                "Routing identity mismatch"
            )

            guard = report["B6_guard"]

            need(
                guard["guard_restored"]
                and guard["catalogue_routing_rejections"] == 0,
                "B6 guard failure"
            )

            if b["routing"] == "directed":
                need(
                    direction["wrong_way_max_m"] == 0
                    and guard["routing_calls_checked"] > 0,
                    "Directed routing validation failed"
                )

                need(
                    routing["nodes"] == 474
                    and routing["arcs"] == 1237
                    and routing["strongly_connected_component_sizes"]
                        == [472, 1, 1],
                    "Directed graph fingerprint mismatch"
                )

            # The existing validator has already checked
            # scientific outcomes and terminal request accounting.
            # No arm-level outcome summaries are generated here.

            target = attempt / "commit_candidate"
            target.mkdir()

            zp = target / "archive.zip"
            manifest = compress(raw, zp)

            job = (
                adapter.analysis_receipt_job(b)
                if b["phase"] in ("confirmatory", "technical_pilot")
                else b["job"]
            )

            rec = {
                "kind": "T1D_COMPRESSED_COMMIT",
                "execution_id": eid,
                "phase": b["phase"],
                "job": job,
                "run_identity": ident(b),
                "identity": {
                    **ident(b),
                    "routing_record": routing
                },
                "archive_sha256": sha(zp),
                "archive_bytes": zp.stat().st_size,
                "file_manifest": manifest,
                "core": validated["core"],
                "archive_validated": True,
                "operating_system": rel["operating_system"],
                "direction_audit": direction,
                "B6_guard": guard,
                "worker_cpu_s": usage["cpu_s"],
                "peak_rss_KiB": usage["peak_rss_KiB"],
                "controller_wall_s": elapsed,
                "initial_fleet": settings["initial_fleet"]
            }

            files = archive_members(zp, manifest)

            if b["phase"] == "backward_compatibility":
                verify(b["archived_receipt"], b["archived_receipt_sha256"])
                old = read(b["archived_receipt"])

                verify(b["archived_archive"], b["archived_archive_sha256"])
                old_files = archive_members(
                    b["archived_archive"], old["file_manifest"]
                )

                frozen = next(
                    x for x in jobs.values()
                    if x["phase"] == "frozen_engine_identity"
                )

                old_b = {
                    **b,
                    "engine": frozen["engine"],
                    "engine_sha256": frozen["engine_sha256"]
                }

                old_context = {
                    "run_identity": old["identity"],
                    "operating_system":
                        rel["historical_platform_by_job"][b["job"]["id"]]
                }

                compare_pair(
                    old_b, b, old_context, rec,
                    old_files, files
                )

                rec["B1_comparison_passed"] = True

            durable(target / "controller_receipt.json", rec)

            final = root / "commits" / eid

            need(not final.exists(), "Duplicate commit")

            os.rename(target, final)
            fsdir(final.parent)

            # Delete only the newly created transient attempt,
            # after verified durable archive publication.
            shutil.rmtree(attempt)
            fsdir(root / "attempts")

            return rec

        def stage_run(stage):
            marker = root / "active_stage.json"

            if marker.exists():
                marker.unlink()

            durable(marker, {
                "scope": args.scope,
                "stage": stage,
                "release_sha256": args.release_sha256,
                "approval_sha256": approval_hash
            })

            pending = deque(stages[stage])

            while pending or active:
                gate(root)

                while pending and len(active) < 5:
                    eid = pending.popleft()
                    b = jobs[eid]

                    attempt = root / "attempts" / eid
                    attempt.mkdir()

                    raw = attempt / "raw"
                    raw.mkdir()

                    durable(raw / "attempt.json", {
                        "identity": ident(b), "binding": b
                    })

                    log = (raw / "worker.log").open("xb")

                    cmd = [
                        sys.executable, "-I", "-B",
                        str(Path(__file__).resolve()),
                        "--scope", args.scope,
                        "--release-sha256", args.release_sha256,
                        "--child-id", eid,
                        "--stage", stage
                    ]

                    start = time.monotonic()

                    try:
                        proc = subprocess.Popen(
                            cmd,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            cwd=raw,
                            start_new_session=True,
                            pass_fds=(lock.fileno(),),
                            env={
                                **env,
                                "V2_ROUTING_MODE": b["routing"],
                                "T1D_PARENT_PID": str(os.getpid()),
                                "T1D_LOCK_FD": str(lock.fileno()),
                                "T1D_RELEASE": args.release_sha256,
                                "T1D_STAGE": stage
                            }
                        )
                    except BaseException:
                        log.close()
                        raise

                    active[eid] = (proc, log, start, b, attempt)

                    print("START", eid, flush=True)

                for eid, item in list(active.items()):
                    proc, log, start, b, attempt = item
                    elapsed = time.monotonic() - start

                    need(elapsed <= 900, "Worker timeout: " + eid)

                    rc = proc.poll()

                    if rc is None:
                        continue

                    log.close()

                    need(rc == 0, "Worker failure: " + eid)

                    records[eid] = finish(
                        eid, b, attempt, elapsed
                    )

                    del active[eid]

                    print("VALIDATED", eid, flush=True)

                if pending or active:
                    time.sleep(0.2)

            need(
                all(eid in records for eid in stages[stage]),
                "Stage incomplete"
            )

        try:
            if args.scope == "technical":
                stage_run("B1_historical_replays")

                need(
                    all(
                        records[eid]["B1_comparison_passed"]
                        for eid in stages["B1_historical_replays"]
                    ),
                    "B1 gate incomplete"
                )

                print("B1: 24/24 PASS", flush=True)

                stage_run("B2_frozen_engine_identity")
                stage_run("B2_undirected_pilot")

                for eid in stages["B2_frozen_engine_identity"]:
                    lb = jobs[eid]
                    rid = lb["paired_execution_id"]

                    lr, lf = archive_data(eid)
                    rr, rf = archive_data(rid)

                    compare_pair(lb, jobs[rid], lr, rr, lf, rf)

                print("B2: 24/24 PASS", flush=True)

                stage_run("remaining_directed_pilot")

                u = {
                    pair_key(jobs[eid]): records[eid]
                    for eid in stages["B2_undirected_pilot"]
                }

                d = {
                    pair_key(jobs[eid]): records[eid]
                    for eid in stages["remaining_directed_pilot"]
                }

                need(len(u) == len(d) == 24 and set(u) == set(d),
                     "Pilot pairing failure")

                for k in u:
                    need(
                        u[k]["core"]["canonical_sha256"]
                        == d[k]["core"]["canonical_sha256"]
                        and u[k]["initial_fleet"] == d[k]["initial_fleet"],
                        "B3 scientific identity mismatch"
                    )

                pilot = list(u.values()) + list(d.values())

                need(
                    all(
                        x["direction_audit"]["wrong_way_max_m"] == 0
                        and x["B6_guard"]["routing_calls_checked"] > 0
                        and x["B6_guard"]["catalogue_routing_rejections"] == 0
                        for x in d.values()
                    ),
                    "Live directed B5/B6 failure"
                )

                wall = max(x["controller_wall_s"] for x in pilot)
                cpu = sum(x["worker_cpu_s"] for x in pilot)
                projected = cpu / 48 * 1536 / 3600

                need(wall <= 180, "Pilot wall-clock gate")
                need(projected <= 24, "Projected CPU-hours gate")

                need(len(records) == 96, "Technical accounting")

                durable(root / "TECHNICAL_COMPLETE.json", {
                    "status": "TECHNICAL_GATES_PASS",
                    "release_sha256": args.release_sha256,
                    "technical_approval_sha256": approval_hash,
                    "technical_executions": 96,
                    "pilot_jobs": 48,
                    "B1_passed": 24,
                    "B2_passed": 24,
                    "B3_passed": 24,
                    "B5_passed": 48,
                    "B6_directed_passed": 24,
                    "max_pilot_wall_s": wall,
                    "projected_production_cpu_hours": projected,
                    "max_peak_rss_KiB": max(
                        x["peak_rss_KiB"] for x in pilot
                    ),
                    "undirected_reconstructed_wrong_way_m": math.fsum(
                        x["direction_audit"]["wrong_way_max_m"]
                        for x in u.values()
                    ),
                    "directed_reconstructed_wrong_way_m": 0.0,
                    "production_executions": 0,
                    "receipt_sha256": {
                        eid: sha(
                            root / "commits" / eid
                            / "controller_receipt.json"
                        )
                        for eid in records
                    }
                })

                print(
                    "TECHNICAL_GATES_PASS_PRODUCTION_BLOCKED",
                    flush=True
                )

            else:
                stage_run("confirmatory")

                need(len(records) == 1536, "Production incomplete")

                # Endpoint extraction only after every job passes.
                receipt_dir = root / "analysis_receipts"
                receipt_dir.mkdir()

                endpoints = []

                for eid in stages["confirmatory"]:
                    rec, zp = read_commit(root, eid)

                    need(rec == records[eid], "Final receipt drift")

                    p = receipt_dir / (eid + ".json")

                    original = (
                        root / "commits" / eid / "controller_receipt.json"
                    )

                    shutil.copyfile(original, p)
                    verify(p, sha(original))

                    j = rec["job"]

                    endpoints.append({
                        "job_id": j["id"],
                        "seed": j["seed"],
                        "routing": j["routing"],
                        "fleet_id": j["fleet_id"],
                        "port_id": j["port_id"],
                        "scenario": j["scenario"],
                        "algorithm": j["algorithm"],
                        "requests": j["requests"],
                        "unserved_requests":
                            rec["core"]["unserved_requests"],
                        "canonical_sha256":
                            rec["core"]["canonical_sha256"],
                        "engine_sha256":
                            rec["identity"]["engine_sha256"],
                        "graph_sha256":
                            rec["identity"]["graph_sha256"],
                        "receipt_sha256": sha(p)
                    })

                with (root / "endpoints.csv").open("x", newline="") as f:
                    writer = csv.DictWriter(
                        f, fieldnames=list(endpoints[0])
                    )
                    writer.writeheader()
                    writer.writerows(endpoints)
                    f.flush()
                    os.fsync(f.fileno())

                durable(root / "PRODUCTION_COMPLETE.json", {
                    "status": "PRODUCTION_COMPLETE_ANALYSIS_PENDING",
                    "release_sha256": args.release_sha256,
                    "approval_sha256": approval_hash,
                    "jobs_completed": 1536,
                    "endpoints_sha256": sha(root / "endpoints.csv"),
                    "automatic_retries": 0,
                    "interim_analysis": False
                })

                print("PRODUCTION_COMPLETE_ANALYSIS_PENDING", flush=True)

        except BaseException as exc:
            for proc, log, start, b, attempt in active.values():
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass

            for proc, log, start, b, attempt in active.values():
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()

                log.close()

            durable(root / "FAILED.json", {
                "scope": args.scope,
                "release_sha256": args.release_sha256,
                "error": repr(exc),
                "committed_executions": sorted(records),
                "automatic_retries": 0,
                "analysis_authorised": False
            })

            raise

if __name__ == "__main__":
    main()
