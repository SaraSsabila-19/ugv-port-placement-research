#!/usr/bin/env python3
"""Frozen analysis for the W8-T1D matched directed-versus-undirected UTP experiment (v0.2).

Usage:
    python3 -I t1d_analysis.py <endpoints.csv> <job_registry.csv> <workload_manifest.csv> \
        <release.json> <receipts_dir> <out.json>

Inputs
  endpoints.csv          one row per executed confirmatory job: job_id, seed, routing, fleet_id,
                         port_id, scenario, algorithm, requests, unserved_requests,
                         canonical_sha256, engine_sha256, graph_sha256, receipt_sha256
  job_registry.csv       frozen registry; only phase == "confirmatory" rows are used
  workload_manifest.csv  frozen once at workload generation: workload_group, phase, seed,
                         scenario, requests, canonical_sha256 (one row per canonical workload)
  release.json           {"engine_sha256": ..., "graph_sha256": ...} for the production release
  receipts_dir           <job_id>.json execution receipts written by the controller

The script stops with an error and writes nothing on any integrity failure:
  registry: wrong size, duplicate job_id, duplicate or missing factorial configuration,
            a seed index mapped to more than one seed, inconsistent workload groups;
  endpoints: missing columns or values, non-integer or out-of-range counts, request count
            other than 150, malformed fingerprints, missing, duplicated or unregistered jobs,
            any field that differs from the registry;
  binding:  a workload hash that differs from the frozen manifest entry of its own
            workload group, or a manifest that does not cover exactly the registered groups;
  receipts: missing receipt, SHA-256 of the receipt file different from receipt_sha256,
            any receipt field that differs from the endpoint row, an unvalidated archive,
            engine or graph fingerprints different from the release.

Primary estimands (family of two, Bonferroni, two-sided 97.5% paired-t intervals):
    A_D  = mean over seeds of the directed-network mismatch contrast
    dA   = mean over seeds of A_D(k) - A_U(k)
A primary estimand whose seed-level SD is at most 1e-12 is classified
DEGENERATE_CONSTANT_CONTRAST: the constant value is reported, no interval is formed,
and no equivalence or precision is inferred.
"""
import hashlib
import json
import os
import re
import sys

import numpy as np
import pandas as pd
from scipy import stats

ALPHA = 0.05
FAMILY = 2
DELTA = 0.5          # historical practical reference, percentage points
TOL = 1e-12          # numerical zero for sign counts and degenerate variance
BOOT_REPS = 20000
BOOT_SEED = 20261213
N_SEEDS = 32
N_JOBS = 1536
REQUESTS = 150
CELLS = [("Fplus", "Pminus"), ("Fplus", "Pplus"), ("Fminus", "Pplus"), ("Fminus", "Pminus")]
LEVELS = {
    "routing": {"undirected", "directed"},
    "scenario": {"nominal", "academic", "hostel"},
    "algorithm": {"greedy", "hungarian"},
    "fleet_id": {"Fplus", "Fminus"},
    "port_id": {"Pplus", "Pminus"},
}
FACTORS = ["seed_index", "fleet_id", "port_id", "scenario", "algorithm", "routing"]
HEX64 = re.compile(r"[0-9a-f]{64}")
UINT = re.compile(r"[0-9]+")
ENDPOINT_COLS = ["job_id", "seed", "routing", "fleet_id", "port_id", "scenario", "algorithm",
                 "requests", "unserved_requests", "canonical_sha256", "engine_sha256",
                 "graph_sha256", "receipt_sha256"]
MANIFEST_COLS = ["workload_group", "phase", "seed", "scenario", "requests", "canonical_sha256"]


def fail(msg):
    raise SystemExit(f"INTEGRITY FAILURE: {msg}")


def read_str_csv(path, required):
    d = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[])
    missing = [c for c in required if c not in d.columns]
    if missing:
        fail(f"{os.path.basename(path)} lacks columns {missing}")
    for c in required:
        blank = d[c].str.strip() == ""
        if blank.any():
            fail(f"{os.path.basename(path)}: {int(blank.sum())} missing value(s) in column {c}")
    return d


def as_uint(series, name):
    bad = ~series.str.fullmatch(UINT)
    if bad.any():
        fail(f"non-integer value(s) in {name}: {series[bad].head(3).tolist()}")
    return series.map(int)


def check_hex(series, name):
    bad = ~series.str.fullmatch(HEX64)
    if bad.any():
        fail(f"malformed fingerprint(s) in {name}: {series[bad].head(3).tolist()}")


def load_registry(path):
    reg = read_str_csv(path, ["job_id", "phase", "seed_index", "seed", "fleet_id", "port_id",
                              "scenario", "algorithm", "routing", "requests", "workload_group"])
    reg = reg[reg.phase == "confirmatory"].copy()
    if len(reg) != N_JOBS:
        fail(f"registry has {len(reg)} confirmatory jobs, expected {N_JOBS}")
    if reg.job_id.duplicated().any():
        fail("registry has duplicated job_id")
    reg["seed_index"] = as_uint(reg.seed_index, "registry seed_index")
    reg["seed"] = as_uint(reg.seed, "registry seed")
    reg["requests"] = as_uint(reg.requests, "registry requests")
    if not (reg.requests == REQUESTS).all():
        fail("registry request count differs from 150")
    for f, allowed in LEVELS.items():
        if not set(reg[f]) <= allowed:
            fail(f"registry has unknown {f} levels {sorted(set(reg[f]) - allowed)}")
    if {(f, p) for f, p in zip(reg.fleet_id, reg.port_id)} != set(CELLS):
        fail("registry cells differ from the four mismatch cells")
    if reg.duplicated(FACTORS).any():
        fail("registry has duplicated factorial configurations")
    if set(reg.seed_index) != set(range(N_SEEDS)):
        fail("registry seed indices are not 0..31")
    if reg.groupby("seed_index").seed.nunique().max() != 1 or reg.seed.nunique() != N_SEEDS:
        fail("registry maps a seed index to more than one seed, or seeds repeat across indices")
    g = reg.groupby("workload_group")
    if len(g) != N_SEEDS * 3 or not (g.size() == 16).all():
        fail("registry workload groups are not 96 groups of 16 jobs")
    if (g.seed.nunique() != 1).any() or (g.scenario.nunique() != 1).any():
        fail("a registry workload group mixes seeds or scenarios")
    return reg


def load_manifest(path, reg):
    man_all = read_str_csv(path, MANIFEST_COLS)
    check_hex(man_all.canonical_sha256, "workload manifest")
    if man_all.canonical_sha256.duplicated().any():
        fail("two workloads in the manifest (any phase) share one fingerprint")
    man = man_all[man_all.phase == "confirmatory"].copy()
    if man.workload_group.duplicated().any():
        fail("workload manifest lists a workload group twice")
    if set(man.workload_group) != set(reg.workload_group):
        fail("workload manifest groups differ from the registered confirmatory groups")
    if man.canonical_sha256.duplicated().any():
        fail("two confirmatory workloads share one fingerprint")
    man["seed"] = as_uint(man.seed, "manifest seed")
    if not (as_uint(man.requests, "manifest requests") == REQUESTS).all():
        fail("manifest request count differs from 150")
    ref = reg.drop_duplicates("workload_group").set_index("workload_group")
    m = man.set_index("workload_group")
    if not ((m.seed == ref.seed.reindex(m.index)).all()
            and (m.scenario == ref.scenario.reindex(m.index)).all()):
        fail("workload manifest seed or scenario differs from the registry")
    return m.canonical_sha256


def load(endpoints_path, registry_path, manifest_path, release_path, receipts_dir):
    reg = load_registry(registry_path)
    man = load_manifest(manifest_path, reg)
    rel = json.load(open(release_path))
    for k in ("engine_sha256", "graph_sha256"):
        if not isinstance(rel.get(k), str) or not HEX64.fullmatch(rel[k]):
            fail(f"release {k} missing or malformed")
    ep = read_str_csv(endpoints_path, ENDPOINT_COLS)
    if ep.job_id.duplicated().any():
        fail("duplicated job_id in endpoints")
    missing = set(reg.job_id) - set(ep.job_id)
    extra = set(ep.job_id) - set(reg.job_id)
    if missing or extra:
        fail(f"job mismatch: {len(missing)} missing, {len(extra)} unregistered")
    for c in ("canonical_sha256", "engine_sha256", "graph_sha256", "receipt_sha256"):
        check_hex(ep[c], c)
    ep["requests"] = as_uint(ep.requests, "requests")
    ep["unserved_requests"] = as_uint(ep.unserved_requests, "unserved_requests")
    ep["seed"] = as_uint(ep.seed, "endpoint seed")
    if not (ep.requests == REQUESTS).all():
        fail("request count differs from 150")
    if (ep.unserved_requests > ep.requests).any():
        fail("unserved count above request count")
    d = reg.merge(ep, on="job_id", suffixes=("", "_ep"))
    for c in ("seed", "routing", "fleet_id", "port_id", "scenario", "algorithm", "requests"):
        bad = d[c] != d[f"{c}_ep"]
        if bad.any():
            fail(f"endpoint {c} differs from the registry for {int(bad.sum())} job(s)")
    bound = d.workload_group.map(man)
    if not (d.canonical_sha256 == bound).all():
        fail(f"{int((d.canonical_sha256 != bound).sum())} job(s) carry a workload hash different "
             "from the frozen manifest entry of their own workload group")
    if not (d.engine_sha256 == rel["engine_sha256"]).all():
        fail("engine fingerprint differs from the release")
    if not (d.graph_sha256 == rel["graph_sha256"]).all():
        fail("graph fingerprint differs from the release")
    for r in d.itertuples():
        p = os.path.join(receipts_dir, f"{r.job_id}.json")
        if not os.path.isfile(p):
            fail(f"receipt missing for {r.job_id}")
        raw = open(p, "rb").read()
        if hashlib.sha256(raw).hexdigest() != r.receipt_sha256:
            fail(f"receipt fingerprint mismatch for {r.job_id}")
        rc = json.loads(raw)
        job, core, ident = rc.get("job", {}), rc.get("core", {}), rc.get("identity", {})
        checks = {
            "job_id": (job.get("id"), r.job_id), "seed": (job.get("seed"), r.seed),
            "routing": (job.get("routing"), r.routing), "fleet_id": (job.get("fleet_id"), r.fleet_id),
            "port_id": (job.get("port_id"), r.port_id), "scenario": (job.get("scenario"), r.scenario),
            "algorithm": (job.get("algorithm"), r.algorithm), "requests": (job.get("requests"), r.requests),
            "unserved_requests": (core.get("unserved_requests"), r.unserved_requests),
            "canonical_sha256": (core.get("canonical_sha256"), r.canonical_sha256),
            "engine_sha256": (ident.get("engine_sha256"), r.engine_sha256),
            "graph_sha256": (ident.get("graph_sha256"), r.graph_sha256),
        }
        bad = [k for k, (a, b) in checks.items() if type(a) is not type(b) or a != b]
        if bad:
            fail(f"receipt of {r.job_id} differs from endpoint row in {bad}")
        if rc.get("archive_validated") is not True:
            fail(f"archive of {r.job_id} not validated")
    d["L"] = 100.0 * d.unserved_requests / d.requests
    return d


def mismatch(c):
    return 0.5 * ((c[("Fplus", "Pminus")] - c[("Fplus", "Pplus")])
                  + (c[("Fminus", "Pplus")] - c[("Fminus", "Pminus")]))


def paired_interval(x, family=FAMILY):
    x = np.asarray(x, dtype=float)
    n = x.size
    mean, sd = float(x.mean()), float(x.std(ddof=1))
    se = sd / np.sqrt(n)
    tq = float(stats.t.ppf(1 - ALPHA / (2 * family), n - 1))
    out = dict(n=n, mean_pp=mean, sd_pp=sd, se_pp=se, t_quantile=tq,
               interval_pp=[mean - tq * se, mean + tq * se], interval_level=1 - ALPHA / family,
               degenerate_constant=bool(sd <= TOL))
    if out["degenerate_constant"]:
        out["interval_pp"] = None
        out["constant_value_pp"] = mean
    return out


def boot(x):
    rng = np.random.default_rng(BOOT_SEED)
    x = np.asarray(x, dtype=float)
    m = x[rng.integers(0, x.size, size=(BOOT_REPS, x.size))].mean(axis=1)
    return [float(np.quantile(m, 0.0125)), float(np.quantile(m, 0.9875))]


def signs(x):
    x = np.asarray(x, dtype=float)
    return dict(positive=int((x > TOL).sum()), zero=int((np.abs(x) <= TOL).sum()),
                negative=int((x < -TOL).sum()))


def classify_AD(est):
    if est["degenerate_constant"]:
        return "DEGENERATE_CONSTANT_CONTRAST"
    lo, hi = est["interval_pp"]
    if hi < 0:
        return "reversed"
    if lo > 0:
        if lo >= DELTA:
            return "positive_practically_relevant"
        if hi < DELTA:
            return "positive_below_practical_reference"
        return "positive_size_uncertain"
    if -DELTA < lo and hi < DELTA:
        return "null_within_practical_reference"
    return "inconclusive"


def classify_dA(est):
    if est["degenerate_constant"]:
        return "DEGENERATE_CONSTANT_CONTRAST"
    lo, hi = est["interval_pp"]
    if hi < 0:
        return "lower_under_directed_within_reference" if lo > -DELTA else "lower_under_directed"
    if lo > 0:
        return "higher_under_directed_within_reference" if hi < DELTA else "higher_under_directed"
    if -DELTA < lo and hi < DELTA:
        return "no_material_change"
    return "unresolved"


def analyse(d):
    cm = d.groupby(["routing", "seed_index", "fleet_id", "port_id"]).L.mean().unstack(["fleet_id", "port_id"])
    A_U = mismatch(cm.loc["undirected"]).sort_index()
    A_D = mismatch(cm.loc["directed"]).sort_index()
    dA = A_D - A_U
    eAD, edA = paired_interval(A_D), paired_interval(dA)
    out = {"primary": {
        "A_D": {**eAD, "classification": classify_AD(eAD), "seed_values_pp": A_D.tolist()},
        "dA": {**edA, "classification": classify_dA(edA), "seed_values_pp": dA.tolist()}}}
    desc = {}
    desc["A_U_fresh_seed_replication"] = {**paired_interval(A_U), "seed_values_pp": A_U.tolist(),
                                          "note": "not pooled with the archived Experiment 1 estimate"}
    desc["bootstrap_97.5_percentile"] = {"A_D": boot(A_D), "dA": boot(dA), "reps": BOOT_REPS, "seed": BOOT_SEED}
    desc["seed_sign_counts"] = {"A_D": signs(A_D), "dA": signs(dA)}
    desc["wilcoxon_dA_p"] = float(stats.wilcoxon(dA).pvalue) if (np.abs(dA) > TOL).any() else None
    cell4 = d.groupby(["routing", "seed_index"]).L.mean().unstack("routing")
    desc["routing_main_effect_mean_L"] = paired_interval(cell4["directed"] - cell4["undirected"], family=1)
    desc["cell_means_pp"] = {f"{r}|{f}|{p}": float(v) for (r, f, p), v in
                             d.groupby(["routing", "fleet_id", "port_id"]).L.mean().items()}
    for by in ("scenario", "algorithm"):
        sub = {}
        for lvl, g in d.groupby(by):
            c = g.groupby(["routing", "seed_index", "fleet_id", "port_id"]).L.mean().unstack(["fleet_id", "port_id"])
            sub[lvl] = {"A_D_mean_pp": float(mismatch(c.loc["directed"]).mean()),
                        "A_U_mean_pp": float(mismatch(c.loc["undirected"]).mean())}
        desc[f"by_{by}"] = sub
    blk = d.pivot_table(index=["routing", "seed_index", "scenario", "algorithm"],
                        columns=["fleet_id", "port_id"], values="L")
    desc["block_sign_counts_A"] = {r: signs(mismatch(blk.loc[r])) for r in ("undirected", "directed")}
    out["descriptive"] = desc
    out["settings"] = dict(alpha=ALPHA, family_size=FAMILY, practical_reference_pp=DELTA,
                           zero_tolerance_pp=TOL, n_seeds=N_SEEDS, n_jobs=N_JOBS, version="0.2")
    return out


def main(endpoints, registry, manifest, release, receipts, out_path):
    d = load(endpoints, registry, manifest, release, receipts)
    res = analyse(d)
    with open(out_path, "w") as fh:
        json.dump(res, fh, indent=1, sort_keys=True)
        fh.write("\n")


if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
