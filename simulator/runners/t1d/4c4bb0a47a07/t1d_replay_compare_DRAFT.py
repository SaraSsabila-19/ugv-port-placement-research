
import csv
import io
import json
import math
import hashlib
from pathlib import Path, PurePosixPath

class ReplayMismatch(RuntimeError):
    pass

def need(ok, message):
    if not ok:
        raise ReplayMismatch(message)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def same(a, b):
    return json.dumps(
        a, sort_keys=True, allow_nan=False
    ) == json.dumps(
        b, sort_keys=True, allow_nan=False
    )

def locate(files, name):
    matches = [
        p for p in files
        if PurePosixPath(p).name == name
    ]
    need(len(matches) == 1, "Member ambiguity: " + name)
    return matches[0]

def check_numeric(value, label):
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise ReplayMismatch("Invalid numeric field: " + label)
    need(
        math.isfinite(number) and number >= 0,
        "Invalid timing field: " + label
    )

def csv_table(raw):
    table = list(csv.reader(
        io.StringIO(raw.decode("utf-8-sig"))
    ))
    need(bool(table), "CSV header missing")
    header = table[0]
    need(len(header) == len(set(header)), "Duplicate column")
    need(
        all(len(r) == len(header) for r in table[1:]),
        "CSV row shape mismatch"
    )
    return header, table[1:]

def compare_csv(left, right, rule, name):
    ha, a = csv_table(left)
    hb, b = csv_table(right)

    need(ha == hb, name + ": header mismatch")
    need(len(a) == len(b), name + ": row count mismatch")

    columns = rule["columns"] if isinstance(rule, dict) else rule
    need(set(columns) <= set(ha), name + ": missing allowlist column")

    mask = {ha.index(k) for k in columns}

    if isinstance(rule, dict):
        need(
            rule["rows_where"] == "event_type == RUNTIME"
            and "event_type" in ha,
            "Unknown conditional rule"
        )
        event_col = ha.index("event_type")

    for index, (x, y) in enumerate(zip(a, b), 1):
        active = not isinstance(rule, dict) or (
            x[event_col] == y[event_col] == "RUNTIME"
        )

        for col, (u, v) in enumerate(zip(x, y)):
            if active and col in mask:
                if u != v:
                    # Equal empty entries are retained; changing
                    # numeric timing data to a blank is rejected.
                    if ha[col] != "budget_missed":
                        check_numeric(u, ha[col])
                        check_numeric(v, ha[col])
                    else:
                        need(
                            u in ("0", "1", "True", "False")
                            and v in ("0", "1", "True", "False"),
                            "Invalid budget flag"
                        )
                continue

            need(
                u == v,
                f"{name}: row {index}, column {ha[col]}"
            )


def canonical_execution(obj):
    expected = {
        "mode": "headless",
        "tick_sleep_s": 0.0,
        "flush_every_ticks": 200,
        "velocity_log_enabled": False,
        "max_sim_s": 14400
    }

    need(type(obj) is dict, "Invalid execution metadata")
    need(set(obj) == set(expected), "Execution key mismatch")

    need(
        type(obj["mode"]) is str
        and obj["mode"] == "headless",
        "Execution mode mismatch"
    )

    need(
        type(obj["velocity_log_enabled"]) is bool
        and obj["velocity_log_enabled"] is False,
        "Velocity logging mismatch"
    )

    for key in (
        "tick_sleep_s", "flush_every_ticks", "max_sim_s"
    ):
        value = obj[key]
        need(
            type(value) in (int, float)
            and math.isfinite(value)
            and value == expected[key],
            "Execution value mismatch: " + key
        )

    return expected

def normalize_settings(raw, context):
    s = json.loads(raw)

    need(
        s["backend_source"]["sha256"] == context["engine_sha256"],
        "Incorrect backend source fingerprint"
    )
    need(
        s["backend_source"]["size_bytes"] == context["engine_size"],
        "Incorrect backend source size"
    )
    need(
        s["shared_ride_model"]["source_sha256"]
        == context["engine_sha256"],
        "Incorrect nested model fingerprint"
    )
    need(
        s["environment"]["operating_system"]
        == context["operating_system"],
        "Unregistered operating-system metadata"
    )
    need(
        same(s["network_validation"], context["identity"]),
        "Controller identity mismatch"
    )
    need(
        s["run_id"] == context["job_id"],
        "Run ID mismatch"
    )
    need(
        s["canonical_workload"] == {
            "filename": "canonical_requests.csv",
            "sha256": context["canonical_sha256"],
            "request_count": 150
        },
        "Canonical metadata mismatch"
    )
    s["execution"] = canonical_execution(s["execution"])

    # Only these independently validated fields are normalized.
    s["backend_source"]["sha256"] = "<verified source>"
    s["backend_source"]["size_bytes"] = "<verified size>"
    s["shared_ride_model"]["source_sha256"] = "<verified source>"
    s["environment"]["operating_system"] = "<verified platform>"
    s["network_validation"] = "<verified controller identity>"

    return s

def normalize_model(raw, context):
    obj = json.loads(raw)
    need(
        obj["source_sha256"] == context["engine_sha256"],
        "Incorrect model source fingerprint"
    )
    obj["source_sha256"] = "<verified source>"
    return obj

def normalize_headless(raw, context):
    obj = json.loads(raw)

    need(
        "wall_time_s" in obj and "results_dir" in obj,
        "Missing headless allowlist keys"
    )
    check_numeric(obj["wall_time_s"], "wall_time_s")
    need(
        Path(obj["results_dir"]).name == context["job_id"],
        "Headless results directory identity"
    )

    obj["wall_time_s"] = "<verified timing>"
    obj["results_dir"] = "<verified job directory>"
    return obj

def compare(left, right, lc, rc, allow):
    need(
        set(left) == set(right),
        "Archive file membership differs"
    )

    need(
        lc["job_id"] == rc["job_id"]
        and lc["canonical_sha256"] == rc["canonical_sha256"],
        "Scientific replay identity differs"
    )

    for basename in allow["wall_clock_columns"]:
        locate(left, basename)

    for basename in (
        "run_settings.json",
        "shared_ride_model.json",
        "headless_status.json",
        "canonical_requests.csv"
    ):
        locate(left, basename)

    for files, context in ((left, lc), (right, rc)):
        path = locate(files, "canonical_requests.csv")
        need(
            digest(files[path]) == context["canonical_sha256"],
            "Canonical workload fingerprint"
        )

    controller_files = set(allow["controller_files"]["files"])

    engine_paths = {
        pattern.replace("<scenario>", lc["scenario"])
               .replace("<job>", lc["job_id"])
        for pattern in allow["engine_source_files"]["files"]
    }

    need(
        engine_paths <= set(left),
        "Engine source member missing"
    )

    need(
        controller_files <= set(left),
        "Controller member missing"
    )

    # Controller files are validated separately against their
    # release, attempt, prepared payload and receipt identities.
    # They are not compared byte for byte here.

    for path in sorted(left):
        a, b = left[path], right[path]
        name = PurePosixPath(path).name

        if path in controller_files:
            continue

        if path in engine_paths:
            need(
                digest(a) == lc["engine_sha256"]
                and digest(b) == rc["engine_sha256"],
                "Engine snapshot mismatch: " + path
            )
            continue

        if name in allow["wall_clock_columns"]:
            compare_csv(
                a, b,
                allow["wall_clock_columns"][name],
                name
            )
            continue

        if name == "run_settings.json":
            need(
                same(
                    normalize_settings(a, lc),
                    normalize_settings(b, rc)
                ),
                "Unlisted run-settings difference"
            )
            continue

        if name == "shared_ride_model.json":
            need(
                same(
                    normalize_model(a, lc),
                    normalize_model(b, rc)
                ),
                "Unlisted model difference"
            )
            continue

        if name == "headless_status.json":
            need(
                same(
                    normalize_headless(a, lc),
                    normalize_headless(b, rc)
                ),
                "Unlisted headless-status difference"
            )
            continue

        need(a == b, "Nonvolatile file differs: " + path)

    return True
