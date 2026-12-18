#!/usr/bin/env python3
"""Regression tests for t1d_analysis.py (v0.2). Synthetic data only; no simulation output.

Usage: python3 -I test_t1d_analysis.py <job_registry.csv> <t1d_analysis.py> <out_dir>
Exit status 0 only if every test gives its expected outcome.
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd

ENGINE = hashlib.sha256(b"synthetic patched engine").hexdigest()
GRAPH = hashlib.sha256(b"synthetic graph").hexdigest()


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def build(reg_all, case_dir, shift_U, shift_D, noise=1.0, route_shift=3.0, seed=1):
    """Write a complete valid input set; return paths and in-memory tables for mutation."""
    os.makedirs(case_dir, exist_ok=True)
    reg = reg_all[reg_all.phase == "confirmatory"]
    pil = reg_all[reg_all.phase == "technical_pilot"]
    man = pd.concat([g.drop_duplicates("workload_group") for g in (reg, pil)])
    man = man[["workload_group", "phase", "seed", "scenario", "requests"]].copy()
    man["canonical_sha256"] = [h("workload|" + w) for w in man.workload_group]
    rng = np.random.default_rng(seed)
    base = {w: rng.normal(27, 4) for w in reg.workload_group.unique()}
    rows, receipts = [], {}
    wl = dict(zip(man.workload_group, man.canonical_sha256))
    for r in reg.itertuples():
        sh = (shift_D if r.routing == "directed" else shift_U)[(r.fleet_id, r.port_id)]
        mu = base[r.workload_group] + sh + (route_shift if r.routing == "directed" else 0) + rng.normal(0, noise)
        u = int(np.clip(round(mu), 0, 150))
        rc = {"archive_validated": True,
              "job": {"id": r.job_id, "seed": int(r.seed), "routing": r.routing, "fleet_id": r.fleet_id,
                      "port_id": r.port_id, "scenario": r.scenario, "algorithm": r.algorithm,
                      "requests": int(r.requests)},
              "core": {"unserved_requests": u, "canonical_sha256": wl[r.workload_group]},
              "identity": {"engine_sha256": ENGINE, "graph_sha256": GRAPH}}
        receipts[r.job_id] = rc
        rows.append(dict(job_id=r.job_id, seed=str(r.seed), routing=r.routing, fleet_id=r.fleet_id,
                         port_id=r.port_id, scenario=r.scenario, algorithm=r.algorithm,
                         requests=str(r.requests), unserved_requests=str(u),
                         canonical_sha256=wl[r.workload_group], engine_sha256=ENGINE,
                         graph_sha256=GRAPH, receipt_sha256=""))
    return dict(reg=reg_all.copy(), man=man, ep=pd.DataFrame(rows), receipts=receipts,
                release={"engine_sha256": ENGINE, "graph_sha256": GRAPH})


def write(case, d):
    os.makedirs(case, exist_ok=True)
    rdir = os.path.join(case, "receipts")
    shutil.rmtree(rdir, ignore_errors=True)
    os.makedirs(rdir)
    ep = d["ep"].copy()
    for jid, rc in d["receipts"].items():
        raw = json.dumps(rc, sort_keys=True).encode()
        open(os.path.join(rdir, f"{jid}.json"), "wb").write(raw)
        if d.get("keep_receipt_hash") is None:
            ep.loc[ep.job_id == jid, "receipt_sha256"] = hashlib.sha256(raw).hexdigest()
    if d.get("post_ep"):
        ep = d["post_ep"](ep)
    paths = {k: os.path.join(case, f) for k, f in
             (("ep", "endpoints.csv"), ("reg", "registry.csv"), ("man", "manifest.csv"), ("rel", "release.json"))}
    ep.to_csv(paths["ep"], index=False)
    d["reg"].to_csv(paths["reg"], index=False)
    d["man"].to_csv(paths["man"], index=False)
    json.dump(d["release"], open(paths["rel"], "w"))
    if d.get("post_files"):
        d["post_files"](case, paths)
    return paths, rdir


def run(script, case, d):
    paths, rdir = write(case, d)
    out = os.path.join(case, "result.json")
    if os.path.exists(out):
        os.remove(out)
    p = subprocess.run([sys.executable, "-I", script, paths["ep"], paths["reg"], paths["man"],
                        paths["rel"], rdir, out], capture_output=True, text=True)
    if p.returncode:
        msg = (p.stderr or p.stdout).strip().splitlines()
        return {"status": "STOP", "message": msg[-1] if msg else "", "output_written": os.path.exists(out)}
    j = json.load(open(out))["primary"]
    return {"status": "OK", "A_D": j["A_D"]["classification"], "dA": j["dA"]["classification"],
            "A_D_mean": round(j["A_D"]["mean_pp"], 3), "dA_mean": round(j["dA"]["mean_pp"], 3)}


def main(reg_path, script, out_dir):
    reg_all = pd.read_csv(reg_path, dtype=str, keep_default_na=False)
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    aligned = {("Fplus", "Pplus"): 0, ("Fminus", "Pminus"): 0, ("Fplus", "Pminus"): 4, ("Fminus", "Pplus"): 4}
    attn = {("Fplus", "Pplus"): 0, ("Fminus", "Pminus"): 0, ("Fplus", "Pminus"): 2.5, ("Fminus", "Pplus"): 2.5}
    rev = {("Fplus", "Pplus"): 3, ("Fminus", "Pminus"): 3, ("Fplus", "Pminus"): 0, ("Fminus", "Pplus"): 0}
    zero = {k: 0 for k in aligned}
    base = build(reg_all, os.path.join(out_dir, "_base"), aligned, aligned)

    def mut(fn):
        d = copy.deepcopy(base)
        fn(d)
        return d

    def ep_set(col, value, row=0):
        def f(d):
            d["ep"].loc[row, col] = value
        return f

    def rc_set(section, key, value, row=0):
        def f(d):
            jid = d["ep"].job_id.iloc[row]
            d["receipts"][jid][section][key] = value
        return f

    tests = []
    # positive controls (classification)
    tests += [
        ("valid_null_exact", build(reg_all, os.path.join(out_dir, "_b1"), aligned, aligned, noise=0.0),
         ("OK", "DEGENERATE_CONSTANT_CONTRAST", "DEGENERATE_CONSTANT_CONTRAST")),
        ("valid_null_noisy", base, ("OK", "positive_practically_relevant", "no_material_change")),
        ("valid_attenuated_1pp", build(reg_all, os.path.join(out_dir, "_b2"), aligned, attn),
         ("OK", "positive_practically_relevant", "lower_under_directed")),
        ("valid_reversed", build(reg_all, os.path.join(out_dir, "_b3"), aligned, rev),
         ("OK", "reversed", "lower_under_directed")),
        ("valid_no_penalty", build(reg_all, os.path.join(out_dir, "_b4"), zero, zero),
         ("OK", "null_within_practical_reference", "no_material_change")),
    ]
    # constant directed contrast with varying undirected contrast: only A_D degenerate
    dc = build(reg_all, os.path.join(out_dir, "_b5"), aligned, aligned)
    for r in dc["ep"].itertuples():
        if r.routing == "directed":
            reg_row = dc["reg"][dc["reg"].job_id == r.job_id].iloc[0]
            u = 30 + (4 if (r.fleet_id, r.port_id) in (("Fplus", "Pminus"), ("Fminus", "Pplus")) else 0)
            dc["ep"].loc[r.Index, "unserved_requests"] = str(u)
            dc["receipts"][r.job_id]["core"]["unserved_requests"] = u
    tests.append(("valid_constant_A_D_only", dc, ("OK", "DEGENERATE_CONSTANT_CONTRAST", None)))
    # the three negative controls reported by the external check
    tests += [
        ("missing_unserved_count", mut(lambda d: (ep_set("unserved_requests", "")(d))), ("STOP", "missing value")),
        ("fractional_unserved_count", mut(lambda d: (ep_set("unserved_requests", "34.5")(d), rc_set("core", "unserved_requests", 34.5)(d))), ("STOP", "non-integer")),
        ("missing_workload_fingerprint", mut(lambda d: (ep_set("canonical_sha256", "")(d))), ("STOP", "missing value")),
    ]
    # further count and fingerprint controls
    tests += [
        ("integer_written_as_float", mut(lambda d: ep_set("unserved_requests", "34.0")(d)), ("STOP", "non-integer")),
        ("negative_unserved", mut(lambda d: ep_set("unserved_requests", "-1")(d)), ("STOP", "non-integer")),
        ("unserved_above_requests", mut(lambda d: (ep_set("unserved_requests", "151")(d), rc_set("core", "unserved_requests", 151)(d))), ("STOP", "above request count")),
        ("nonnumeric_unserved", mut(lambda d: ep_set("unserved_requests", "NA")(d)), ("STOP", "non-integer")),
        ("requests_149", mut(lambda d: ep_set("requests", "149")(d)), ("STOP", "request count")),
        ("short_fingerprint", mut(lambda d: ep_set("canonical_sha256", "a" * 63)(d)), ("STOP", "malformed fingerprint")),
        ("uppercase_fingerprint", mut(lambda d: ep_set("canonical_sha256", d["ep"].canonical_sha256.iloc[0].upper())(d)), ("STOP", "malformed fingerprint")),
        ("missing_engine_fingerprint", mut(lambda d: ep_set("engine_sha256", "")(d)), ("STOP", "missing value")),
        ("missing_column", mut(lambda d: d.update(ep=d["ep"].drop(columns=["graph_sha256"]))), ("STOP", "lacks columns")),
    ]
    # job set and registry controls
    tests += [
        ("missing_job", mut(lambda d: d.update(ep=d["ep"].iloc[1:].reset_index(drop=True))), ("STOP", "job mismatch")),
        ("duplicate_job_row", mut(lambda d: d.update(ep=pd.concat([d["ep"], d["ep"].iloc[[3]]], ignore_index=True))), ("STOP", "duplicated job_id")),
        ("unregistered_job", mut(lambda d: d.update(post_ep=lambda ep: ep.assign(job_id=np.where(ep.job_id == "T1DM-0000", "T1DM-9999", ep.job_id)))), ("STOP", "job mismatch")),
        ("registry_duplicate_factorial_config", mut(lambda d: d["reg"].update(pd.DataFrame({"routing": np.where(d["reg"].job_id == "T1DM-0001", d["reg"].routing.iloc[0], d["reg"]["routing"])}, index=d["reg"].index))), ("STOP", "duplicated factorial")),
        ("registry_seed_inconsistent", mut(lambda d: d["reg"].update(pd.DataFrame({"seed": np.where(d["reg"].job_id == "T1DM-0005", "12345", d["reg"]["seed"])}, index=d["reg"].index))), ("STOP", "seed")),
    ]
    # receipt controls
    tests += [
        ("endpoint_routing_differs_from_registry", mut(lambda d: (ep_set("routing", "directed" if d["ep"].routing.iloc[0] == "undirected" else "undirected")(d))), ("STOP", "differs from the registry")),
        ("receipt_unserved_mismatch", mut(rc_set("core", "unserved_requests", 77)), ("STOP", "receipt of")),
        ("receipt_routing_mismatch", mut(rc_set("job", "routing", "other")), ("STOP", "receipt of")),
        ("receipt_engine_mismatch", mut(rc_set("identity", "engine_sha256", h("other engine"))), ("STOP", "receipt of")),
        ("receipt_file_tampered", mut(lambda d: d.update(post_files=lambda case, p: open(os.path.join(case, "receipts", "T1DM-0000.json"), "ab").write(b" "))), ("STOP", "receipt fingerprint mismatch")),
        ("receipt_missing", mut(lambda d: d.update(post_files=lambda case, p: os.remove(os.path.join(case, "receipts", "T1DM-0000.json")))), ("STOP", "receipt missing")),
        ("archive_not_validated", mut(lambda d: d["receipts"]["T1DM-0000"].__setitem__("archive_validated", False)), ("STOP", "not validated")),
        ("release_engine_differs", mut(lambda d: d["release"].__setitem__("engine_sha256", h("other"))), ("STOP", "engine fingerprint differs")),
    ]
    # workload binding controls
    def pilot_hash(d):
        ph = d["man"][d["man"].phase == "technical_pilot"].canonical_sha256.iloc[0]
        jid = d["ep"].job_id.iloc[0]
        d["ep"].loc[0, "canonical_sha256"] = ph
        d["receipts"][jid]["core"]["canonical_sha256"] = ph

    def group_hash_swap(d):
        g = d["reg"][d["reg"].phase == "confirmatory"].workload_group.unique()
        other = d["man"].set_index("workload_group").canonical_sha256[g[1]]
        jid = d["reg"][d["reg"].workload_group == g[0]].job_id.iloc[0]
        i = d["ep"].index[d["ep"].job_id == jid][0]
        d["ep"].loc[i, "canonical_sha256"] = other
        d["receipts"][jid]["core"]["canonical_sha256"] = other
    tests += [
        ("production_job_carries_pilot_workload_hash", mut(pilot_hash), ("STOP", "own workload group")),
        ("job_carries_another_groups_hash", mut(group_hash_swap), ("STOP", "own workload group")),
        ("manifest_group_missing", mut(lambda d: d.update(man=d["man"].iloc[1:])), ("STOP", "manifest groups differ")),
        ("manifest_duplicate_hash", mut(lambda d: d["man"].update(pd.DataFrame({"canonical_sha256": np.where(np.arange(len(d["man"])) == 1, d["man"].canonical_sha256.iloc[0], d["man"]["canonical_sha256"])}, index=d["man"].index))), ("STOP", "share one fingerprint")),
    ]

    results, ok = [], True
    for name, d, expect in tests:
        res = run(script, os.path.join(out_dir, name), d)
        if expect[0] == "STOP":
            passed = (res["status"] == "STOP" and not res["output_written"]
                      and (expect[1] is None or expect[1] in res["message"]))
        else:
            passed = (res["status"] == "OK" and res["A_D"] == expect[1]
                      and (expect[2] is None or res["dA"] == expect[2]))
        ok &= passed
        results.append({"test": name, "expected": list(expect), "result": res, "passed": passed})
        print(f"{'PASS' if passed else 'FAIL'}  {name:46s} {res}")
    json.dump({"all_passed": ok, "tests": results}, open(os.path.join(out_dir, "REGRESSION_RESULTS.json"), "w"), indent=1)
    for sub in os.listdir(out_dir):
        if os.path.isdir(os.path.join(out_dir, sub)):
            shutil.rmtree(os.path.join(out_dir, sub))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(*sys.argv[1:])
