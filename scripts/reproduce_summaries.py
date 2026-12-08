#!/usr/bin/env python3
"""Recompute the statistical summaries from the lowest-level evidence in the archive.

No simulation is run and no archived file is written. Every value is recomputed
here and compared with the archived summary tables in
archive/packages/R25B_Final_Followup_v1/tables/ (the last frozen table set).

Evidence used, lowest level first:
  UTP (W2): the 3,072 fresh receipts in archive/C2_reproducibility_v1/campaigns/W2/receipts.zip
            (job metadata from protocol.json). Hashes are checked against the
            completion receipt before use.
  UM (W4):  archive/packages/R19_Cross_Network_Results_v1/evidence/w4_job_endpoints.csv,
            receipt hashes checked against the frozen W4 completion report.
  Job-level exports (cohorts, depot access, operating metrics):
            archive/packages/R22D_Comparative_Evidence_v1/evidence/. The UTP export is
            cross-checked job by job against the W2 receipts. The UM export is
            cross-checked job by job against the W4 endpoint export.
  W1, W3, Stress, W2 shutdown: frozen final_analysis_v1.json values, which
            scripts/verify_campaigns.py recomputes from receipts.

Statistical definitions are those of the frozen analysis plans:
  per seed block, unserved per 100 requests averaged over 3 scenarios x 2 dispatchers
  for each cell; equal_fleet = A_balanced - A; unequal_fleet = A_balanced_unequal_fleet
  - A_proportional; interaction = unequal_fleet - equal_fleet; paired t intervals over
  128 seed blocks; interaction at 95%; simple effects at 98.75% (UTP, family of four)
  and 97.5% (UM, family of two).

Usage: python scripts/reproduce_summaries.py
Writes: results/tables/*.csv and results/verification/summary_reproduction.json
"""
import csv
import hashlib
import json
import math
import statistics as st
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

from scipy.stats import t as student_t

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'archive'
W2 = A / 'C2_reproducibility_v1/campaigns/W2'
R19 = A / 'packages/R19_Cross_Network_Results_v1'
R22D = A / 'packages/R22D_Comparative_Evidence_v1/evidence'
R25B = A / 'packages/R25B_Final_Followup_v1'
OUT_T = ROOT / 'results/tables'
OUT_V = ROOT / 'results/verification'
CELLS = ['A', 'A_balanced', 'A_balanced_unequal_fleet', 'A_proportional']
SCEN = ['nominal', 'academic', 'hostel']
ALGS = ['greedy', 'hungarian']
LEVEL = {('UTP', 'equal_fleet'): 0.9875, ('UTP', 'unequal_fleet'): 0.9875, ('UTP', 'interaction'): 0.95,
         ('UM', 'equal_fleet'): 0.975, ('UM', 'unequal_fleet'): 0.975, ('UM', 'interaction'): 0.95}
TOL = 1e-9


def sha(b):
    return hashlib.sha256(b).hexdigest()


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def rcsv(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


def wcsv(name, rows):
    OUT_T.mkdir(parents=True, exist_ok=True)
    with open(OUT_T / name, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def paired_t(v, level):
    m, sd = st.mean(v), st.stdev(v)
    half = student_t.ppf((1 + level) / 2, len(v) - 1) * sd / math.sqrt(len(v))
    return m, sd, m - half, m + half


def contrasts(m):
    e = m['A_balanced'] - m['A']
    u = m['A_balanced_unequal_fleet'] - m['A_proportional']
    return dict(equal_fleet=e, unequal_fleet=u, interaction=u - e)


def compare(name, mine, ref, keys, numeric, relative=()):
    """Compare two lists of dict rows matched on keys. Returns a result record.

    Columns in `relative` (p-values and other very small numbers) are compared on
    relative difference only, so that an absolute tolerance cannot hide a change."""
    idx = {tuple(r[k] for k in keys): r for r in ref}
    worst, problems, checked = 0.0, [], 0
    if len(mine) != len(ref):
        problems.append(f'row count {len(mine)} vs {len(ref)}')
    for r in mine:
        k = tuple(str(r[x]) for x in keys)
        o = idx.get(k)
        if o is None:
            problems.append(f'no reference row for {k}')
            continue
        for c in numeric:
            a, b = float(r[c]), float(o[c])
            checked += 1
            d = abs(a - b)
            worst = max(worst, d)
            ok = (math.isclose(a, b, rel_tol=TOL, abs_tol=0) if c in relative
                  else math.isclose(a, b, rel_tol=TOL, abs_tol=TOL))
            if not ok:
                problems.append(f'{k} {c}: {a} vs {b}')
    return dict(table=name, reference=f'archive/packages/R25B_Final_Followup_v1/tables/{name}',
                values_compared=checked, max_abs_difference=worst,
                status='reproduced' if not problems else 'mismatch', problems=problems[:20])


def load_utp():
    prot = json.loads((W2 / 'protocol.json').read_bytes())
    comp = json.loads((W2 / 'completion_receipt.json').read_bytes())
    need(sha((W2 / 'protocol.json').read_bytes()) == comp['protocol_sha256'], 'W2 protocol chain')
    jobs = []
    with zipfile.ZipFile(W2 / 'receipts.zip') as z:
        for i, j in enumerate(prot['jobs']):
            n = f'{i:04d}.json'
            b = z.read(n)
            need(sha(b) == comp['receipt_hashes'][n], 'W2 receipt hash ' + n)
            if j['phase'] != 'extension':
                continue
            x = json.loads(b)['record']
            need(x['trial_seed'] == prot['trial_seeds'][j['index']], 'W2 seed')
            jobs.append(dict(job_number=i, seed_index=j['index'], seed=x['trial_seed'], scenario=j['scenario'],
                             cell=j['cell'], algorithm=j['algorithm'], completed=x['completed_requests'],
                             unserved=x['unserved_requests'], requests=x['requests'], duration_s=x['duration_s'],
                             shutdown=x['shutdown_fleet_time_percent'], run_id=x['run_id']))
    need(len(jobs) == 3072, 'W2 fresh job count')
    return jobs


def load_um():
    rel = json.loads((R19 / 'evidence/CONFIRM_RELEASE.json').read_bytes())
    comp = json.loads((R19 / 'evidence/completion_frozen.json').read_bytes())
    rows = rcsv(R19 / 'evidence/w4_job_endpoints.csv')
    need(len(rows) == 3072, 'W4 job count')
    jobs = []
    for x, j in zip(rows, rel['jobs']):
        need(x['job_id'] == j['id'] and x['cell'] == j['cell'] and x['scenario'] == j['scenario'], 'W4 identity')
        need(x['receipt_sha256'] == comp['receipt_sha256'][j['id']], 'W4 receipt hash')
        jobs.append(dict(job_id=x['job_id'], seed_index=int(x['seed_index']), seed=int(x['seed']),
                         scenario=x['scenario'], cell=x['cell'], algorithm=x['algorithm'],
                         completed=int(x['completed_requests']), unserved=int(x['unserved_requests']), requests=150))
    return jobs


def seed_contrasts(jobs):
    per = defaultdict(lambda: defaultdict(list))
    for j in jobs:
        per[j['seed_index']][j['cell']].append(j['unserved'] * 100 / j['requests'])
    need(set(per) == set(range(128)) and all(len(v[c]) == 6 for v in per.values() for c in CELLS), 'seed grid')
    return {i: contrasts({c: st.mean(per[i][c]) for c in CELLS}) for i in range(128)}


def main():
    checks, notes = [], []
    utp, um = load_utp(), load_um()
    nets = {'UTP': utp, 'UM': um}

    # Seed contrasts, main intervals, episode scale.
    sc = {n: seed_contrasts(j) for n, j in nets.items()}
    seed_rows = []
    for n in nets:
        seeds = {j['seed_index']: j['seed'] for j in nets[n]}
        for i in range(128):
            seed_rows.append(dict(network=n, seed_index=i, seed=seeds[i], **sc[n][i]))
    wcsv('seed_contrasts.csv', seed_rows)
    checks.append(compare('seed_contrasts.csv (R19 results)', seed_rows,
                          rcsv(R19 / 'results/seed_contrasts.csv'), ['network', 'seed_index'],
                          ['equal_fleet', 'unequal_fleet', 'interaction']))
    checks[-1]['reference'] = 'archive/packages/R19_Cross_Network_Results_v1/results/seed_contrasts.csv'
    main_rows = []
    for n in nets:
        for k in ['equal_fleet', 'unequal_fleet', 'interaction']:
            v = [sc[n][i][k] for i in range(128)]
            m, sd, lo, hi = paired_t(v, LEVEL[n, k])
            main_rows.append(dict(network=n, contrast=k, n=128, estimate=m, sd=sd, lower=lo, upper=hi,
                                  CI_pct=LEVEL[n, k] * 100, requests_per_150_episode=m * 1.5,
                                  episode_CI_lower=lo * 1.5, episode_CI_upper=hi * 1.5,
                                  positive=sum(x > 1e-10 for x in v), negative=sum(x < -1e-10 for x in v),
                                  zero=sum(abs(x) <= 1e-10 for x in v)))
    wcsv('main_contrasts.csv', main_rows)
    checks.append(compare('Table03_main_contrasts.csv', main_rows, rcsv(R25B / 'tables/Table03_main_contrasts.csv'),
                          ['network', 'contrast'], ['estimate', 'lower', 'upper', 'CI_pct', 'requests_per_150_episode',
                                                    'episode_CI_lower', 'episode_CI_upper']))

    # Frozen-analysis cross-check (the interval values recorded at freeze time).
    w2a = json.loads((W2 / 'final_analysis_v1.json').read_bytes())
    w4a = json.loads((R25B / 'evidence/W4_analysis.json').read_bytes())
    frozen = {('UTP', 'interaction'): w2a['intervals']['primary']['interaction'],
              ('UTP', 'equal_fleet'): w2a['intervals']['service_secondary']['port_at_equal_fleet'],
              ('UTP', 'unequal_fleet'): w2a['intervals']['service_secondary']['port_at_unequal_fleet'],
              ('UM', 'interaction'): w4a['primary_interaction'],
              ('UM', 'equal_fleet'): w4a['secondary_equal_fleet_balancing'],
              ('UM', 'unequal_fleet'): w4a['secondary_unequal_fleet_balancing']}
    fz = []
    for r in main_rows:
        f = frozen[r['network'], r['contrast']]
        est = f.get('mean', f.get('estimate'))
        fz.append(dict(key=f"{r['network']} {r['contrast']}", ok=all(math.isclose(a, b, rel_tol=TOL, abs_tol=TOL)
                       for a, b in [(r['estimate'], est), (r['lower'], f['lower']), (r['upper'], f['upper'])])))
    checks.append(dict(table='frozen analysis intervals (W2 final_analysis_v1.json, W4 analysis)',
                       reference='archive/C2_reproducibility_v1/campaigns/W2/final_analysis_v1.json; '
                                 'archive/packages/R25B_Final_Followup_v1/evidence/W4_analysis.json',
                       values_compared=len(fz) * 3, status='reproduced' if all(x['ok'] for x in fz) else 'mismatch',
                       problems=[x['key'] for x in fz if not x['ok']]))

    # Cell means and strata.
    cm, strata = [], []
    for n, jobs in nets.items():
        for c in CELLS:
            u = sum(j['unserved'] for j in jobs if j['cell'] == c)
            req = sum(j['requests'] for j in jobs if j['cell'] == c)
            cm.append(dict(network=n, cell=c, mean_unserved_per_100=u * 100 / req, unserved_requests=u,
                           request_instances=req))
        for s in SCEN:
            for al in ALGS:
                m = {c: st.mean(j['unserved'] * 100 / j['requests'] for j in jobs
                                if j['scenario'] == s and j['algorithm'] == al and j['cell'] == c) for c in CELLS}
                strata.append(dict(network=n, scenario=s, algorithm=al, **m, **contrasts(m)))
    wcsv('cell_means.csv', cm)
    wcsv('strata.csv', strata)
    checks.append(compare('TableS01_cell_means.csv', cm, rcsv(R25B / 'tables/TableS01_cell_means.csv'),
                          ['network', 'cell'], ['mean_unserved_per_100', 'unserved_requests', 'request_instances']))
    checks.append(compare('TableS06_strata.csv', strata, rcsv(R25B / 'tables/TableS06_strata.csv'),
                          ['network', 'scenario', 'algorithm'], CELLS + ['equal_fleet', 'unequal_fleet', 'interaction']))

    # Job-level exports, cross-checked against receipts and endpoints.
    ux = rcsv(R22D / 'UTP/utp_job_cohorts.csv')
    byjob = {j['job_number']: j for j in utp}
    bad = [r['job_number'] for r in ux if not (int(r['job_number']) in byjob and
           int(r['completed']) == byjob[int(r['job_number'])]['completed'] and
           int(r['unserved']) == byjob[int(r['job_number'])]['unserved'] and
           r['run_id'] == byjob[int(r['job_number'])]['run_id'] and
           math.isclose(float(r['duration_s']), byjob[int(r['job_number'])]['duration_s'], abs_tol=1e-6))]
    checks.append(dict(table='R22D UTP job export vs W2 receipts', reference='archive/packages/R22D_Comparative_Evidence_v1/evidence/UTP/utp_job_cohorts.csv',
                       values_compared=len(ux) * 4, status='reproduced' if not bad and len(ux) == 3072 else 'mismatch',
                       problems=bad[:20]))
    mx = rcsv(R22D / 'UM/job_regime.csv')
    umj = {j['job_id']: j for j in um}
    bad = [r['job_id'] for r in mx if not (r['job_id'] in umj and int(r['completed']) == umj[r['job_id']]['completed']
                                            and int(r['unserved']) == umj[r['job_id']]['unserved'])]
    checks.append(dict(table='R22D UM job export vs W4 endpoints', reference='archive/packages/R22D_Comparative_Evidence_v1/evidence/UM/job_regime.csv',
                       values_compared=len(mx) * 2, status='reproduced' if not bad and len(mx) == 3072 else 'mismatch',
                       problems=bad[:20]))

    # Arrival cohorts.
    labels = [('0-10min', 'arrival_0_10min'), ('10-20min', 'arrival_10_20min'), ('20-30min', 'arrival_20_30min')]
    coh = []
    for n, rows in [('UTP', ux), ('UM', mx)]:
        for lab, col in labels:
            rq = sum(int(r[col + '_requests']) for r in rows)
            un = sum(int(r[col + '_unserved']) for r in rows)
            coh.append(dict(network=n, arrival_cohort=lab, requests=rq, unserved=un, unserved_pct=un * 100 / rq,
                            unserved_per_episode=un / len(rows)))
        need(sum(c['requests'] for c in coh if c['network'] == n) == 460800, 'cohort request total')
    wcsv('arrival_cohorts.csv', coh)
    checks.append(compare('TableS02_arrival_cohorts.csv', coh, rcsv(R25B / 'tables/TableS02_arrival_cohorts.csv'),
                          ['network', 'arrival_cohort'], ['requests', 'unserved', 'unserved_pct', 'unserved_per_episode']))

    # Operating metrics.
    ops = []
    for n, rows, fleet in [('UTP', ux, 12), ('UM', mx, 12)]:
        comp = [int(r['completed']) for r in rows]
        dur = [float(r['duration_s']) for r in rows]
        req = 150 * len(rows)
        ops.append(dict(network=n, jobs=len(rows), requests=req, completed=sum(comp), unserved=req - sum(comp),
                        unserved_pct=(req - sum(comp)) * 100 / req, mean_completed_per_episode=st.mean(comp),
                        mean_completed_per_vehicle=st.mean(comp) / fleet, mean_duration_min=st.mean(dur) / 60,
                        pooled_completions_per_fleet_hour=sum(comp) / (sum(dur) / 3600),
                        mean_episode_completions_per_fleet_hour=st.mean(c / (d / 3600) for c, d in zip(comp, dur))))
    wcsv('operating_metrics.csv', ops)
    checks.append(compare('Table05_operating_metrics.csv', ops, rcsv(R25B / 'tables/Table05_operating_metrics.csv'),
                          ['network'], ['completed', 'unserved', 'unserved_pct', 'mean_completed_per_episode',
                                        'mean_completed_per_vehicle', 'mean_duration_min',
                                        'pooled_completions_per_fleet_hour', 'mean_episode_completions_per_fleet_hour']))

    # Depot coverage: actual request coverage and static reach recomputed from job and static exports.
    # The hotspot weight share needs the scenario hotspot weights; it is carried over, not recomputed.
    cov = []
    ref_cov = rcsv(R25B / 'tables/TableS03_depot_coverage.csv')
    ud = rcsv(R22D / 'UTP/utp_job_depot_access.csv')
    us = rcsv(R22D / 'UTP/utp_static_access.csv')
    uref = {(r['scenario'], r['role']): r for r in rcsv(R22D / 'UTP/utp_depot_coverage.csv')}
    for (s, role), r in uref.items():
        jobs_s = [x for x in ud if x['scenario'] == s and x['role'] == role]
        st_role = [x for x in us if x['role'] == role]
        cov.append(dict(network='UTP', scenario=s, role=role,
                        covered_nodes=sum(int(x['within_480s']) for x in st_role), positive_nodes=int(r['positive_nodes']),
                        weight_pct=float(r['reference_weight_share']) * 100,
                        actual_pct=sum(int(x['pickup_within_480s']) for x in jobs_s) * 100 / (150 * len(jobs_s)),
                        max_pickup_s=max(float(x['pickup_completion_s']) for x in st_role)))
    mh = rcsv(R22D / 'UM/job_home_roles.csv')
    ms = rcsv(R22D / 'UM/static_depot_access.csv')
    for r in rcsv(R22D / 'UM/depot_access.csv'):
        s, role = r['scenario'], r['role']
        st_role = [x for x in ms if x['role'] == role]
        jobs_s = {x['job_id']: x for x in mh if x['scenario'] == s and x['role'] == role}
        cov.append(dict(network='UM', scenario=s, role=role,
                        covered_nodes=sum(int(x['within_480s']) for x in st_role), positive_nodes=len(st_role),
                        weight_pct=float(r['hotspot_weight_pct']),
                        actual_pct=sum(int(x['pickup_within_480s']) for x in jobs_s.values()) * 100 / (150 * len(jobs_s)),
                        max_pickup_s=max(float(x['pickup_completion_s']) for x in st_role)))
    wcsv('depot_coverage.csv', cov)
    res = compare('TableS03_depot_coverage.csv', cov, ref_cov, ['network', 'scenario', 'role'],
                  ['covered_nodes', 'positive_nodes', 'actual_pct', 'max_pickup_s'])
    res['note'] = 'weight_pct is copied from the R22D export (needs hotspot weights); the other columns are recomputed.'
    checks.append(res)

    # Robustness (exploratory): the original M8 script, run twice.
    # (a) On the archived R19 seed contrasts, which are what the frozen table was built from.
    # (b) On the seed contrasts recomputed here from receipts. These agree with (a) to about
    #     1e-14, but the Wilcoxon test ranks absolute values and treats exact equality as a tie,
    #     so floating-point noise at that level changes the tie structure and the p-value.
    m8 = A / 'packages/R22C_Methodology_Corrections_v1_FIX2/evidence/M8_robustness_checks.py'
    ref_rob = rcsv(R25B / 'tables/TableS05_robustness.csv')

    def run_m8(src):
        with tempfile.TemporaryDirectory() as tmp:
            outp = Path(tmp) / 'm8.csv'
            proc = subprocess.run([sys.executable, '-B', str(m8), str(src), str(outp)],
                                  cwd=tmp, capture_output=True, text=True)
            return (rcsv(outp), '') if proc.returncode == 0 and outp.exists() else (None, proc.stderr[-800:])

    rob_a, err_a = run_m8(R19 / 'results/seed_contrasts.csv')
    rob_b, err_b = run_m8(OUT_T / 'seed_contrasts.csv')
    if rob_a is None or rob_b is None:
        checks.append(dict(table='TableS05_robustness.csv', status='not run', problems=[err_a or err_b]))
    else:
        wcsv('robustness_exploratory.csv', rob_a)
        wcsv('robustness_exploratory_from_receipts.csv', rob_b)
        num = [c for c in rob_a[0] if c not in ('network', 'contrast')]
        pcols = ('signflip_p', 'wilcoxon_p')
        checks.append(compare('TableS05_robustness.csv', rob_a, ref_rob, ['network', 'contrast'], num, relative=pcols))
        checks[-1]['note'] = ('Exploratory. Original M8 script on the archived R19 seed contrasts; '
                              'fixed RNG seed 20261207, 20,000 resamples.')
        sens = compare('TableS05_robustness.csv (receipt-derived input)', rob_b, ref_rob, ['network', 'contrast'],
                       num, relative=pcols)
        nonp = [c for c in num if c not in pcols]
        sens_nonp = compare('x', rob_b, ref_rob, ['network', 'contrast'], nonp)
        sens['status'] = ('reproduced except Wilcoxon p (tie sensitivity)'
                          if sens_nonp['status'] == 'reproduced' and sens['status'] == 'mismatch' else sens['status'])
        sens['note'] = ('Same script on seed contrasts recomputed from receipts. All columns except wilcoxon_p agree. '
                        'Wilcoxon p-values for the three UTP contrasts differ by up to about 28% in relative terms '
                        'because float noise of order 1e-14 splits tied absolute values; every p-value stays below 1e-10. '
                        'The same differences appear under SciPy 1.17.0 and 1.18.1, so they are not a library-version effect.')
        sens['reference_input'] = 'results/tables/seed_contrasts.csv'
        sens['sensitivity_only'] = True
        checks.append(sens)

    # Shutdown: W2 from the frozen operational family (recomputed by verify_campaigns.py) and from receipts;
    # W4 from the job export (exploratory nominal intervals, 95%).
    shut = []
    per = defaultdict(lambda: defaultdict(list))
    for j in utp:
        per[j['seed_index']][j['cell']].append(j['shutdown'])
    lvl = 1 - 0.05 / 6
    for k in ['equal_fleet', 'unequal_fleet', 'interaction']:
        v = [contrasts({c: st.mean(per[i][c]) for c in CELLS})[k] for i in range(128)]
        m, sd, lo, hi = paired_t(v, lvl)
        shut.append(dict(campaign='W2 (UTP)', contrast=('port_at_' + k) if k != 'interaction' else k, n_seeds=128,
                         estimate=m, lower=lo, upper=hi, CI_pct=lvl * 100))
    perm = defaultdict(lambda: defaultdict(list))
    for r in mx:
        perm[int(r['seed_index'])][r['cell']].append(float(r['shutdown_share_vehicle_time']) * 100)
    for k in ['equal_fleet', 'unequal_fleet', 'interaction']:
        v = [contrasts({c: st.mean(perm[i][c]) for c in CELLS})[k] for i in range(128)]
        m, sd, lo, hi = paired_t(v, 0.95)
        shut.append(dict(campaign='W4 (UM)', contrast=('port_at_' + k) if k != 'interaction' else k, n_seeds=128,
                         estimate=m, lower=lo, upper=hi, CI_pct=95.0))
    wcsv('shutdown.csv', shut)
    checks.append(compare('TableS04_shutdown.csv', shut, rcsv(R25B / 'tables/TableS04_shutdown.csv'),
                          ['campaign', 'contrast'], ['estimate', 'lower', 'upper', 'CI_pct']))
    checks[-1]['note'] = ('W2 rows recomputed from receipts with the frozen six-interval operational family. '
                          'W4 rows are exploratory and were never part of a frozen plan.')

    # Supporting campaigns: values read from the frozen analyses (recomputed by verify_campaigns.py).
    C = A / 'C2_reproducibility_v1/campaigns'
    w1 = json.loads((C / 'W1/final_analysis_v1.json').read_bytes())['intervals']
    w3 = json.loads((C / 'W3/final_analysis_v1.json').read_bytes())['intervals']
    sx = json.loads((C / 'Stress/final_analysis_v1.json').read_bytes())
    sup = []
    for fam, key in [('primary', 'dA(E3,150)'), ('energy_sensitivity', 'dA(E0,150)'), ('energy_sensitivity', 'dA(E1,150)'),
                     ('energy_sensitivity', 'dA(E2,150)'), ('operating_point', 'dA(E0,100)'), ('operating_point', 'dA(E3,100)')]:
        x = w1[fam][key]
        sup.append(dict(campaign='W1', contrast=key, estimate=x['mean'], lower=x['lower'], upper=x['upper']))
    x = sx['secondary_service']['A_balanced-A']
    sup.append(dict(campaign='Stress', contrast='A_balanced-A', estimate=x['mean'], lower=x['lower'], upper=x['upper']))
    for key, (fam, name) in {'port_at_FIFO': ('service_secondary', 'port_at_FIFO'),
                             'port_at_low_SOC': ('service_secondary', 'port_at_low_SOC'),
                             'port × charging priority interaction': ('primary', 'interaction'),
                             'policy_at_unequal_ports': ('service_secondary', 'policy_at_unequal_ports'),
                             'policy_at_balanced_ports': ('service_secondary', 'policy_at_balanced_ports')}.items():
        x = w3[fam][name]
        sup.append(dict(campaign='W3', contrast=key, estimate=x['mean'], lower=x['lower'], upper=x['upper']))
    wcsv('supporting_campaigns.csv', sup)
    checks.append(compare('Table04_supporting_frozen_results.csv', sup,
                          rcsv(R25B / 'tables/Table04_supporting_frozen_results.csv'),
                          ['campaign', 'contrast'], ['estimate', 'lower', 'upper']))
    checks[-1]['note'] = 'Read from frozen final analyses. Their recomputation from receipts is in campaign_verification.json.'

    # Correction C-06 (revision 4 addendum): state exceptions explicitly. Sensitivity-only
    # checks do not enter the pass decision, but any that is not fully reproduced is listed
    # by name, with its differing values, in `exceptions` and on screen.
    decision = [c for c in checks if not c.get('sensitivity_only')]
    exceptions = [dict(table=c['table'], status=c['status'], differing_values=c.get('problems', []),
                       note=c.get('note', ''), counted_in_pass_decision=False)
                  for c in checks if c.get('sensitivity_only') and c['status'] != 'reproduced']
    report = dict(checks=checks,
                  checks_in_pass_decision=len(decision),
                  checks_reproduced=sum(c['status'] == 'reproduced' for c in decision),
                  sensitivity_checks=len(checks) - len(decision),
                  exceptions=exceptions,
                  passed=all(c['status'] == 'reproduced' for c in decision),
                  not_recomputed=['Table01_parameters.csv (model settings, documented in docs/simulation_model.md; not a computed table)',
                                  'Table02_campaign_inventory.csv (counts; checked by verify_campaigns.py and reproduce_w4.py)',
                                  'TableS03 weight_pct column (needs scenario hotspot weights not in the job exports)'],
                  simulations_run=0)
    OUT_V.mkdir(parents=True, exist_ok=True)
    (OUT_V / 'summary_reproduction.json').write_text(json.dumps(report, indent=2))
    for c in checks:
        print(f"{c['status']:>11}  {c['table']}  (max diff {c.get('max_abs_difference', 0):.2e})")
        for p in c.get('problems', [])[:5]:
            print('            ', p)
    print(f"{report['checks_reproduced']} of {report['checks_in_pass_decision']} checks in the pass decision reproduced; "
          f"{report['sensitivity_checks']} sensitivity check(s) reported separately")
    for e in exceptions:
        print(f"EXCEPTION (not in pass decision): {e['table']}: {len(e['differing_values'])} differing value(s)")
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
