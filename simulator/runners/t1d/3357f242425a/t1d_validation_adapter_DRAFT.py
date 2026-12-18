
import json
import hashlib
from pathlib import Path

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def sha(path):
    return digest(Path(path).read_bytes())

def read(path):
    return json.loads(Path(path).read_text())

def validate_raw(
    integration, history, raw, job,
    expected_identity, canonical, engine_hash
):
    """Validate archived outputs using both original W5 validators.

    The engine hash must come from the independently
    verified T1D contract, never from the output itself.
    """
    i = integration
    w, v, h = i.w, i.v, i.h

    raw = Path(raw)
    runtime = raw / "runtime"
    folder = runtime / job["scenario"] / "results" / job["id"]

    attempt = read(raw / "attempt.json")
    prepared = read(runtime / "prepared_job.json")
    report = read(runtime / "technical_report.json")

    need(attempt["identity"] == expected_identity,
         "Attempt identity mismatch")

    need(attempt["binding"]["job"] == job,
         "Attempt job mismatch")

    need(
        attempt["binding"]["canonical_sha256"]
        == expected_identity["canonical_sha256"],
        "Attempt workload identity mismatch"
    )

    need(
        prepared["settings"]["network_validation"]
        == expected_identity,
        "Prepared identity mismatch"
    )

    need(
        report["status"] == "W5_RELEASE_ARCHIVE_PASS"
        and report["job"] == job,
        "Worker report identity mismatch"
    )

    need(
        report["confirmatory_execution_authorised"]
        is expected_identity["confirmatory_authorised"],
        "Worker report approval mismatch"
    )

    need(
        (runtime / "canonical_expected.csv").read_bytes()
        == canonical,
        "Expected canonical workload mismatch"
    )

    need(
        digest(canonical)
        == expected_identity["canonical_sha256"],
        "Canonical fingerprint mismatch"
    )

    need(
        (folder / "canonical_requests.csv").read_bytes()
        == canonical,
        "Executed canonical workload mismatch"
    )

    need(
        sha(runtime / job["scenario"] / "app.py")
        == sha(folder / "backend_source.py")
        == engine_hash,
        "Engine snapshot mismatch"
    )

    settings = read(folder / "run_settings.json")

    need(
        settings["backend_source"]["sha256"]
        == settings["shared_ride_model"]["source_sha256"]
        == engine_hash,
        "Engine metadata mismatch"
    )

    need(
        settings["network_validation"] == expected_identity,
        "Completed run identity mismatch"
    )

    need(
        read(runtime / "historical_source_expectation.json")
        == {"original_source_sha256": {"app.py": engine_hash}},
        "Historical validator source expectation mismatch"
    )

    need(
        v.manifest(folder) == report["archive_manifest"],
        "Worker output manifest mismatch"
    )

    prepared["canonical"] = canonical

    # Bind the original validators to the independently
    # authenticated engine for this job. No validator
    # function or scientific acceptance rule is replaced.
    saved = (w.GUARDED, v.GUARDED)

    try:
        w.GUARDED = engine_hash
        v.GUARDED = engine_hash

        validation = i.validate(
            history, runtime, folder, job,
            prepared, expected_identity
        )
    finally:
        w.GUARDED, v.GUARDED = saved

    need(
        validation == report["validation"],
        "Independent disk validation disagreement"
    )

    core = validation["core"]

    need(
        type(core["completed_requests"]) is int
        and type(core["unserved_requests"]) is int
        and core["completed_requests"] >= 0
        and core["unserved_requests"] >= 0
        and core["completed_requests"]
            + core["unserved_requests"] == job["requests"],
        "Terminal request accounting mismatch"
    )

    need(
        core["canonical_sha256"]
        == expected_identity["canonical_sha256"],
        "Validated workload mismatch"
    )

    return validation

def analysis_receipt_job(binding):
    """Map W5 worker job identity to the frozen T1D analysis schema."""
    j = dict(binding["job"])
    r = binding["registry"]

    need(j["id"] == r["job_id"], "Job ID mismatch")
    need(j["seed"] == int(r["seed"]), "Trial seed mismatch")
    need(j["requests"] == int(r["requests"]), "Request count mismatch")

    for key in ("scenario", "algorithm"):
        need(j[key] == r[key], "Factor mismatch: " + key)

    need(binding["routing"] == r["routing"], "Routing mismatch")

    j.update(
        routing=r["routing"],
        fleet_id=r["fleet_id"],
        port_id=r["port_id"]
    )

    return j

def compile_execution_definitions(engine_path, engine_hash):
    """Compile the seven original definitions without binding or running them."""
    import ast

    need(sha(engine_path) == engine_hash, "Engine fingerprint")

    tree = ast.parse(Path(engine_path).read_text())

    names = {
        "run_headless",
        "reset_to_trial",
        "reset_run_state",
        "prepare_run_output_files"
    }

    methods = {"advance", "dispatch", "step"}

    selected = {}

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            selected[node.name] = node

        if isinstance(node, ast.ClassDef) and node.name == "SharedRideEngine":
            for method in node.body:
                if isinstance(method, ast.FunctionDef) and method.name in methods:
                    selected["SharedRideEngine." + method.name] = method

    need(len(selected) == 7, "Execution definition count")

    result = {}

    for name, node in selected.items():
        need(
            isinstance(node.body[0], ast.Raise)
            and "validation only: execution blocked"
                in ast.unparse(node.body[0]),
            "Missing execution guard: " + name
        )

        node.body = node.body[1:]

        result[name] = compile(
            ast.fix_missing_locations(
                ast.Module(body=[node], type_ignores=[])
            ),
            "<approved execution definition: " + name + ">",
            "exec"
        )

    return result
