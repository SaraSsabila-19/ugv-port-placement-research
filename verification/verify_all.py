#!/usr/bin/env python3
"""Verify the whole repository: integrity, provenance and every reported result.

Read-only: nothing in the repository is written, and every file is hashed before and after the
run. No simulator is imported or launched; the archived W9 recomputation runs on a temporary copy.

Sections (run all by default, or name some with --only):
  checksums   every file against SHA256SUMS.txt, and no unlisted file
  provenance  every file against provenance/FILE_PROVENANCE.csv (hash, size, licence, origin)
  manifests   every entry of the original checksum manifests is in the repository (by hash)
              or documented in provenance/ORIGINAL_MANIFEST_COVERAGE.csv
  w5          Experiments 1-3: ten registered contrasts recomputed from the endpoint table
  t1d         directed routing: 1,536 receipts against the endpoints; two contrasts recomputed
  w9          Experiments 4-5: archived independent recomputation rerun; key results
  w4          W4 contrasts recomputed from the endpoint export; reproduced analysis compared
              value by value with the historical analysis; audit flags; designation
  ledger      31,296-row historical ledger; T1D rows against the T1D receipts
  accounting  282 seeds and 15,504 confirmatory episodes; no W4 or reproduction episode
  register    CLAIMS_TO_EVIDENCE.csv: 46 claims, every cited path exists
  tables      results/tables rebuilt in a temporary folder and compared byte for byte
  release     release identifiers (Zenodo DOI, record URLs) consistent wherever they appear
  external    only with --external DIR: every required external archive verified strictly
              (container SHA-256 and size, and every member by path and hash, nothing missing,
              altered, duplicated or added); W5 and W9 receipts checked against the repository

Usage: python verification/verify_all.py [--only SECTION ...] [--external DIR] [--json FILE]
Exit status 0 only if every check that ran passed.
"""
import argparse
import csv
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import external_archives as xa  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TOL = 1e-9
CHECKS = []
NOT_RUN = []
TABLE3 = {('W5B', 'UTP'): (32, 1728), ('W5B', 'UM'): (32, 1728), ('W5CD', 'UTP'): (21, 1512), ('W5CD', 'UM'): (21, 1512),
          ('W5E', 'UTP'): (24, 384), ('W5E', 'UM'): (24, 384), ('T1D', 'UTP'): (32, 1536),
          ('CONF-A', 'UTP'): (16, 1728), ('CONF-A', 'UM'): (16, 1920), ('CONF-C', 'UTP'): (32, 1536), ('CONF-C', 'UM'): (32, 1536)}
# SHA-256 of the 46 claim texts of release 1.0.0, joined with newlines: the Stage 9r3 register, with C19 worded as
# "internal methodological review".
CLAIMS_SHA256 = 'f6abdf4816889881e5a042c9877b0bbb65700ef9bdeba293231a426fd101b51f'


def check(section, name, ok, detail=''):
    CHECKS.append(dict(section=section, check=name, passed=bool(ok), detail=str(detail)[:300]))
    print(f"{'ok  ' if ok else 'FAIL'} [{section}] {name}" + (f' | {detail}' if detail else ''))


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def files():
    return sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*')
                  if p.is_file() and '.git' not in p.relative_to(ROOT).parts and '__pycache__' not in p.parts
                  and p.relative_to(ROOT).parts[0] != 'external_data')


def t_interval(x, m):
    x = np.asarray(x, float)
    n = len(x)
    se = x.std(ddof=1) / math.sqrt(n)
    q = stats.t.ppf(1 - 0.05 / (2 * m), n - 1)
    return x.mean(), x.std(ddof=1), se, x.mean() - q * se, x.mean() + q * se


def rows(p):
    return list(csv.DictReader(open(ROOT / p, newline='')))


# ---------------------------------------------------------------------------------------
def sec_checksums():
    s = 'checksums'
    listed = {}
    for line in (ROOT / 'SHA256SUMS.txt').read_text().splitlines():
        if line.strip():
            d, n = line.split(None, 1)
            listed[n.strip()] = d
    bad = [n for n, d in listed.items() if not (ROOT / n).is_file() or sha(ROOT / n) != d]
    have = set(files()) - {'SHA256SUMS.txt'}
    check(s, f'{len(listed)} files match SHA256SUMS.txt', not bad, bad[:3])
    check(s, 'no file outside SHA256SUMS.txt, none listed but missing', have == set(listed), sorted(have ^ set(listed))[:3])


def sec_provenance():
    s = 'provenance'
    prov = rows('provenance/FILE_PROVENANCE.csv')
    by = {r['path']: r for r in prov}
    bad = [r['path'] for r in prov if not (ROOT / r['path']).is_file() or (ROOT / r['path']).stat().st_size != int(r['bytes'])
           or sha(ROOT / r['path']) != r['sha256']]
    check(s, f'{len(prov)} files match their provenance row (hash and size)', not bad, bad[:3])
    missing = sorted(set(files()) - set(by) - {'SHA256SUMS.txt', 'provenance/FILE_PROVENANCE.csv'})
    check(s, 'every file has a provenance row', not missing, missing[:3])
    check(s, 'every row names a licence and an origin', all(r['licence'] and r['origin'] for r in prov))
    frozen = [r for r in prov if not r['origin'].startswith(('written for release', 'generated'))]
    check(s, f'{len(frozen)} frozen files keep the hash recorded at their origin', not [r for r in frozen if r['path'] in bad])
    return by


def manifest_entries(p):
    out = []
    for line in (ROOT / p).read_text().splitlines():
        if line.strip():
            d, n = line.split(None, 1)
            out.append((n.strip().lstrip('*').removeprefix('./'), d))
    return out


def sec_manifests(prov):
    s = 'manifests'
    in_repo = {r['sha256'] for r in prov.values()} | {sha(ROOT / 'provenance/FILE_PROVENANCE.csv')}
    cov = {(r['manifest'], r['member']): r for r in rows('provenance/ORIGINAL_MANIFEST_COVERAGE.csv')}
    seen, bad, counts = set(), [], defaultdict(int)
    for m in sorted((ROOT / 'provenance/original_manifests').glob('*SHA256SUMS*.txt')):
        rel = m.relative_to(ROOT).as_posix()
        for name, d in manifest_entries(rel):
            c = cov.get((rel, name))
            seen.add((rel, name))
            if c is None or c['sha256'] != d:
                bad.append((rel, name, 'no coverage row'))
                continue
            if c['status'] == 'in_repository':
                if d not in in_repo or not (ROOT / c['location']).is_file() or sha(ROOT / c['location']) != d:
                    bad.append((rel, name, 'not found in repository'))
            elif c['status'] not in ('held_externally', 'excluded') or not c['location']:
                bad.append((rel, name, 'undocumented'))
            counts[c['status']] += 1
    stale = sorted(set(cov) - seen)
    check(s, f'{sum(counts.values())} original manifest entries: ' + ', '.join(f'{v} {k}' for k, v in sorted(counts.items())),
          not bad, bad[:3])
    check(s, 'coverage register has no row without a manifest entry', not stale, stale[:2])


# ---------------------------------------------------------------------------------------
def load_w5():
    out = []
    for r in json.loads((ROOT / 'data/w5/endpoint_table.json').read_text()):
        j = r['job']
        out.append(dict(id=j['id'], stage=j['stage'], network=j['network'], scenario=j['scenario'], algorithm=j['algorithm'],
                        policy=j['policy'], requests=j['requests'], soc=j['soc'], F=j['fleet_id'], P=j['port_id'], seed=j['seed'],
                        unserved=r['unserved_requests'], completed=r['completed_requests'], canonical=r['canonical_sha256'],
                        ok=r['archive_validated'] and not r['synthetic']))
    return out


def sec_w5(w5):
    s = 'w5'
    check(s, 'endpoint table: 7,248 rows, unique IDs, validated, consistent totals',
          len(w5) == 7248 and len({r['id'] for r in w5}) == 7248 and all(r['ok'] and r['completed'] + r['unserved'] == r['requests'] for r in w5))
    cell = {}
    for r in w5:
        k = (r['stage'], r['network'], r['seed'], r['scenario'], r['algorithm'], r['requests'], r['soc'], r['policy'], r['F'], r['P'])
        if k in cell:
            check(s, 'one endpoint per design cell', False, k)
            return
        cell[k] = 100.0 * r['unserved'] / r['requests']
    idx = defaultdict(list)
    for k, v in cell.items():
        idx[(k[0], k[1], k[2], k[5], k[6], k[7], k[8], k[9])].append(v)
    mean = lambda *k: sum(idx[k]) / len(idx[k])
    seeds = defaultdict(set)
    for k in cell:
        seeds[(k[0], k[1])].add(k[2])
    vals = defaultdict(dict)
    for net in ('UTP', 'UM'):
        for sd in seeds[('W5B', net)]:
            c = lambda F, P: mean('W5B', net, sd, 150, 0.25, 'baseline_time', F, P)
            vals[('W5B_mismatch', net)][sd] = 0.5 * ((c('Fplus', 'Pminus') - c('Fplus', 'Pplus')) + (c('Fminus', 'Pplus') - c('Fminus', 'Pminus')))
        for sd in seeds[('W5CD', net)]:
            J = {}
            for d in (100, 150, 200):
                for x in (0.25, 0.5, 0.75):
                    c = lambda F, P: mean('W5CD', net, sd, d, x, 'baseline_time', F, P)
                    J[(d, x)] = (c('Fplus', 'P0') - c('Fplus', 'Pplus')) - (c('F0', 'P0') - c('F0', 'Pplus'))
            vals[('W5CD_SOC_moderation', net)][sd] = sum(J[(d, .75)] - J[(d, .25)] for d in (100, 150, 200)) / 3
            vals[('W5CD_demand_moderation', net)][sd] = sum(J[(200, x)] - J[(100, x)] for x in (.25, .5, .75)) / 3
            vals[('W5CD_joint_secondary', net)][sd] = (J[(200, .75)] - J[(200, .25)]) - (J[(100, .75)] - J[(100, .25)])
        for sd in seeds[('W5E', net)]:
            def J(pol):
                c = lambda F, P: mean('W5E', net, sd, 150, 0.25, pol, F, P)
                return (c('Fplus', 'P0') - c('Fplus', 'Pplus')) - (c('F0', 'P0') - c('F0', 'Pplus'))
            vals[('W5E_policy_moderation', net)][sd] = J('queue_pressure_draft') - J('baseline_time')
    frozen = json.loads((ROOT / 'results/w5/primary_analysis.json').read_text())
    for (name, net), d in sorted(vals.items()):
        f = frozen[f'{name}|{net}']
        m, sdv, se, lo, hi = t_interval(list(d.values()), f['family_size'])
        a, b = np.sort(list(d.values())), np.sort(f['seed_values_pp'])
        diff = max(np.abs(a - b).max(), abs(m - f['mean_pp']), abs(sdv - f['sd_pp']), abs(se - f['se_pp']),
                   abs(lo - f['ci95_familywise_pp'][0]), abs(hi - f['ci95_familywise_pp'][1]))
        check(s, f'{name}|{net}: {m:.3f} [{lo:.3f}, {hi:.3f}] equals the frozen analysis', len(a) == f['n'] and diff <= TOL, f'max diff {diff:.1e}')
    for net, (al, op) in {'UTP': (17.59, 20.10), 'UM': (50.65, 52.28)}.items():
        ks = [k for k in cell if k[0] == 'W5B' and k[1] == net]
        a = sum(cell[k] for k in ks if (k[8], k[9]) in (('Fplus', 'Pplus'), ('Fminus', 'Pminus'))) / (len(ks) / 9 * 2)
        o = sum(cell[k] for k in ks if (k[8], k[9]) in (('Fplus', 'Pminus'), ('Fminus', 'Pplus'))) / (len(ks) / 9 * 2)
        check(s, f'Experiment 1 unserved {net}: aligned {al}%, opposed {op}%', (round(a, 2), round(o, 2)) == (al, op), (round(a, 4), round(o, 4)))


def sec_t1d():
    s = 't1d'
    e = rows('data/t1d/endpoints.csv')
    bad = []
    for r in e:
        p = ROOT / 'data/t1d/receipts' / f"{r['job_id']}.json"
        if not p.is_file() or sha(p) != r['receipt_sha256']:
            bad.append(r['job_id'])
            continue
        rc = json.loads(p.read_text())
        if rc['execution_id'] != r['job_id'] or rc['core']['unserved_requests'] != int(r['unserved_requests']) \
                or rc['core']['canonical_sha256'] != r['canonical_sha256'] or rc['phase'] != 'confirmatory':
            bad.append(r['job_id'])
    n_rec = len(list((ROOT / 'data/t1d/receipts').glob('*.json')))
    check(s, f'1,536 endpoints, each matching its receipt; {n_rec} receipts', len(e) == 1536 and n_rec == 1536 and not bad, bad[:3])
    cell = defaultdict(list)
    for r in e:
        cell[(int(r['seed']), r['routing'], r['scenario'], r['algorithm'], r['fleet_id'], r['port_id'])].append(100 * int(r['unserved_requests']) / int(r['requests']))
    seeds = sorted({k[0] for k in cell})
    A = defaultdict(dict)
    for sd in seeds:
        for rt in ('directed', 'undirected'):
            v = []
            for sc in {k[2] for k in cell}:
                for al in {k[3] for k in cell}:
                    c = lambda F, P: cell[(sd, rt, sc, al, F, P)][0]
                    v.append(0.5 * ((c('Fplus', 'Pminus') - c('Fplus', 'Pplus')) + (c('Fminus', 'Pplus') - c('Fminus', 'Pminus'))))
            A[rt][sd] = sum(v) / len(v)
    fz = json.loads((ROOT / 'results/t1d/T1D_FROZEN_ANALYSIS.json').read_text())
    for key, x in (('A_D', [A['directed'][s_] for s_ in seeds]), ('dA', [A['directed'][s_] - A['undirected'][s_] for s_ in seeds])):
        f = fz['primary'][key]
        m, sdv, se, lo, hi = t_interval(x, fz['settings']['family_size'])
        d = max(np.abs(np.sort(x) - np.sort(f['seed_values_pp'])).max(), abs(m - f['mean_pp']), abs(lo - f['interval_pp'][0]), abs(hi - f['interval_pp'][1]))
        check(s, f'{key}: {m:.3f} [{lo:.3f}, {hi:.3f}] equals the frozen analysis', d <= TOL, f'max diff {d:.1e}')
    return e


def sec_w9():
    s = 'w9'
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        (w / 'step06_metadata').mkdir()
        shutil.copy(ROOT / 'results/w9/A.json', w / 'A.json')
        shutil.copy(ROOT / 'results/w9/C.json', w / 'C.json')
        shutil.copy(ROOT / 'data/w9/endpoints.csv', w / 'endpoints.csv')
        shutil.copy(ROOT / 'experiments/w9_experiments_4_5/step06_metadata/PREDICTION.json', w / 'step06_metadata/PREDICTION.json')
        shutil.copy(ROOT / 'analysis/w9/independent_recompute.py', w / 'independent_recompute.py')
        p = subprocess.run([sys.executable, '-I', '-B', str(w / 'independent_recompute.py')], cwd=w, capture_output=True, text=True)
        same = p.returncode == 0 and (w / 'independent_recompute.json').read_bytes() == (ROOT / 'results/w9/independent_recompute.json').read_bytes()
    check(s, 'archived independent recomputation rerun: output byte-identical to results/w9/independent_recompute.json', same, p.stderr[-200:])
    r = json.loads((ROOT / 'results/w9/independent_recompute.json').read_text())
    check(s, f"recomputation: {r['comparisons']} comparisons, largest difference {r['max_absolute_numeric_difference']:.1e}",
          r['status'].startswith('PRIMARY_AND_POINTWISE_RECOMPUTATION_PASS') and r['max_absolute_numeric_difference'] < 1e-12)
    e = rows('data/w9/endpoints.csv')
    n = defaultdict(int)
    for x in e:
        n[x['stage']] += 1
    check(s, 'endpoints: 3,648 CONF-A and 3,072 CONF-C', dict(n) == {'CONF-A': 3648, 'CONF-C': 3072}, dict(n))
    C = json.loads((ROOT / 'results/w9/C.json').read_text())
    check(s, 'Experiment 5: 11 ports (UTP) and 10 (UM) certified non-inferior',
          (C['UTP']['certified_capacity'], C['UM']['certified_capacity']) == (11, 10))
    md = ROOT / 'experiments/w9_experiments_4_5/step06_metadata'
    bound = {j['job_id']: j for st in ('CONF_A', 'CONF_C') for j in json.loads((md / f'{st}_BOUND.json').read_text())}
    complete = {st: json.loads((md / st / 'COMPLETE.json').read_text()) for st in ('CONF-A', 'CONF-C')}
    ids = [x['job_id'] for x in e]
    check(s, 'endpoint job IDs: 6,720, unique, equal to the bound job registries', len(ids) == len(set(ids)) == 6720 and set(ids) == set(bound))
    man = {r['member']: r['sha256'] for r in rows('provenance/ORIGINAL_MANIFEST_COVERAGE.csv') if r['status'] == 'held_externally' and r['location'] == 'W9_STEP06_EXPORT.zip'}
    want = {f"{bound[j]['stage']}/receipts/{j}.json": complete[bound[j]['stage']]['receipt_sha256'][j] for j in ids}
    check(s, 'STEP06 manifest names exactly one receipt per job, with the SHA-256 in COMPLETE.json (6,720)',
          man == want and all(complete[st]['jobs'] == len(complete[st]['receipt_sha256']) for st in complete),
          [k for k in set(man) ^ set(want)][:3] or [k for k in want if man.get(k) != want[k]][:3])
    return e


def leaves(d, p=''):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from leaves(v, f'{p}/{k}')
    elif isinstance(d, list):
        for i, v in enumerate(d):
            yield from leaves(v, f'{p}/{i}')
    else:
        yield p, d


def sec_w4():
    s = 'w4'
    e = rows('data/w4/w4_job_endpoints.csv')
    L = defaultdict(list)
    for r in e:
        L[(int(r['seed_index']), r['cell'])].append(100 * int(r['unserved_requests']) / (int(r['completed_requests']) + int(r['unserved_requests'])))
    m = lambda si, c: sum(L[(si, c)]) / len(L[(si, c)])
    H = json.loads((ROOT / 'results/w4/historical_W4_analysis.json').read_text())
    d = 0.0
    for x in H['seed_contrasts']:
        si = x['seed_index']
        eq = m(si, 'A_balanced') - m(si, 'A')
        un = m(si, 'A_balanced_unequal_fleet') - m(si, 'A_proportional')
        d = max(d, abs(eq - x['equal_fleet']), abs(un - x['unequal_fleet']), abs(un - eq - x['interaction']))
    check(s, f'128 seed-level W4 contrasts recomputed from the 3,072-row endpoint export', len(e) == 3072 and len(H['seed_contrasts']) == 128 and d <= TOL, f'max diff {d:.1e}')
    pi = [x['interaction'] for x in H['seed_contrasts']]
    mm, sdv, se, lo, hi = t_interval(pi, 1)
    f = H['primary_interaction']
    check(s, f'primary interaction {mm:.3f} [{lo:.3f}, {hi:.3f}] equals the historical analysis',
          max(abs(mm - f['estimate']), abs(lo - f['lower']), abs(hi - f['upper'])) <= TOL)
    R = json.loads((ROOT / 'results/w4/W10_REPRODUCED_ANALYSIS.json').read_text())
    lh, lr = dict(leaves(H)), dict(leaves(R))
    num = [k for k in lh if isinstance(lh[k], (int, float)) and not isinstance(lh[k], bool)]
    prov = {'/release_sha256', '/completion_report_sha256'}
    cat = [k for k in lh if k not in num and k not in prov]
    dmax = max(abs(lh[k] - lr[k]) for k in num) if set(lh) == set(lr) else math.inf
    check(s, f'reproduced analysis: {len(num)} numeric values equal the historical analysis', set(lh) == set(lr) and dmax <= TOL, f'max diff {dmax:.1e}')
    check(s, f'reproduced analysis: {len(cat)} categorical fields equal; release and completion hashes differ', all(lh[k] == lr[k] for k in cat) and all(lh[k] != lr[k] for k in prov))
    a = json.loads((ROOT / 'results/w4/W10_STATISTICAL_AUDIT.json').read_text())
    want = dict(exact_endpoint_reproduction_pass=True, statistical_reproduction_pass=True, statistical_discrepancy_count=0,
                confirmatory_jobs_revalidated=3072, statistical_values_checked=693, absolute_tolerance=1e-9, relative_tolerance=0,
                pilot_included_in_inference=False, historical_receipts_recovered=False, historical_raw_byte_equivalence_claimed=False,
                reproduction_pooled_with_original=False, new_simulations_executed=0)
    wrong = {k: a.get(k) for k, v in want.items() if a.get(k) != v}
    check(s, 'audit flags: exact endpoints, 693 values within 1e-9, no pooling, no receipt recovery, no raw-byte claim', not wrong, wrong)
    check(s, 'audit names both analyses by hash', a['historical_analysis_sha256'] == sha(ROOT / 'results/w4/historical_W4_analysis.json')
          and a['reproduced_analysis_sha256'] == sha(ROOT / 'results/w4/W10_REPRODUCED_ANALYSIS.json'))
    dz = json.loads((ROOT / 'experiments/w4_computational_reproduction/W4_reproduction_designation.json').read_text())
    r = dz['reproduced_W4_dataset']
    check(s, 'designation: 3,168 = 3,072 + 96 re-executed; never pooled; no inference use',
          r['episodes_re_executed'] == 3168 == r['composition']['confirmatory'] + r['composition']['pilot']
          and any('never pooled' in x for x in dz['rules']) and any('Neither the original nor the reproduced' in x for x in dz['rules']))
    return e


def sec_ledger():
    s = 'ledger'
    led = rows('data/historical/historical_execution_seed_ledger.csv')
    n = defaultdict(int)
    for r in led:
        n[r['campaign']] += 1
    rec = json.loads((ROOT / 'provenance/HISTORICAL_RECONCILIATION.json').read_text())
    check(s, f"{len(led):,} ledger rows by campaign equal the reconciliation record", len(led) == 31296 == rec['accepted_historical_execution_rows'] and dict(n) == rec['campaigns'], dict(n))
    t1d = {r['execution_id']: r['receipt_sha256'] for r in led if r['campaign'] == 'T1D_confirmatory'}
    bad = [k for k, h in t1d.items() if not (ROOT / 'data/t1d/receipts' / f'{k}.json').is_file() or sha(ROOT / 'data/t1d/receipts' / f'{k}.json') != h]
    check(s, f'{len(t1d)} T1D ledger rows match the T1D receipts in data/t1d/receipts', len(t1d) == 1536 and not bad, bad[:3])


def sec_accounting(w5, t1d, w9, w4):
    s = 'accounting'
    fam = defaultdict(lambda: [set(), 0])
    src = [(r['stage'], r['network'], int(r['seed'])) for r in w5] + [('T1D', 'UTP', int(r['seed'])) for r in t1d] + \
          [(r['stage'], r['network'], int(r['seed'])) for r in w9]
    for f, n, sd in src:
        fam[(f, n)][0].add(sd)
        fam[(f, n)][1] += 1
    tab = {k: (len(v[0]), v[1]) for k, v in fam.items()}
    check(s, 'all 11 rows of manuscript Table 3 (seeds, episodes per family and network)', tab == TABLE3, {k: v for k, v in tab.items() if TABLE3.get(k) != v})
    seeds = {x[2] for x in src}
    check(s, f'{len(seeds)} distinct seeds and {len(src):,} confirmatory episodes', (len(seeds), len(src)) == (282, 15504))
    w4s = {int(r['seed']) for r in w4}
    check(s, f'no W4 seed ({len(w4s)}) among the confirmatory seeds; the 3,168 W4 reproduction episodes are not counted', not (w4s & seeds))


def sec_register():
    s = 'register'
    reg = rows('CLAIMS_TO_EVIDENCE.csv')
    check(s, '46 claims, C01 to C46', [r['claim_id'] for r in reg] == [f'C{i:02d}' for i in range(1, 47)])
    check(s, 'claim texts as recorded for release 1.0.0 (SHA-256 of the 46 texts)',
          hashlib.sha256('\n'.join(r['claim'] for r in reg).encode()).hexdigest() == CLAIMS_SHA256)
    miss = [(r['claim_id'], p) for r in reg for p in filter(None, (x.strip() for x in r['repository_evidence'].split(';'))) if not (ROOT / p).exists()]
    check(s, 'every repository path cited in the register exists', not miss, miss[:3])
    txt = {r['claim_id']: r['claim'] for r in reg}
    check(s, 'C41 states 15,504 episodes and 282 seeds; C24 states 3,168, 3,072 and 693', all(t in txt['C41'] for t in ('15,504', '282')) and all(t in txt['C24'] for t in ('3,168', '3,072', '693')))


def sec_tables():
    s = 'tables'
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'analysis/make_tables.py'), '--out', tmp], capture_output=True, text=True)
        new = sorted(Path(tmp).glob('*.csv'))
        diff = [f.name for f in new if f.read_bytes() != (ROOT / 'results/tables' / f.name).read_bytes()]
        names = {f.name for f in new} == {f.name for f in (ROOT / 'results/tables').glob('*.csv')}
    check(s, f'{len(new)} tables rebuilt from the frozen outputs, byte-identical to results/tables', p.returncode == 0 and names and not diff, diff or p.stderr[-200:])


def sec_release():
    s = 'release'
    import re
    texts = {p: (ROOT / p).read_text(encoding='utf-8') for p in ('README.md', 'CITATION.cff', 'docs/external_data.md')}
    own = lambda d: not d.endswith(('14912892', '14831830'))  # third-party records cited in the text
    dois = {d for p, t in texts.items() for d in re.findall(r'10\.5281/zenodo\.(\d+)', t) if own(d)}
    dep = [r for r in xa.load_register(ROOT) if r['host'] == 'Zenodo']  # archives deposited in this release's record
    urls = {r['url'] for r in dep if r['url']}
    recs = {m for u in urls for m in re.findall(r'^https://zenodo\.org/records/(\d+)/files/', u)}
    if not dois and not urls:
        check(s, 'no release DOI recorded yet; none half-recorded', True)
        NOT_RUN.append('release DOI not yet recorded (set with provenance/build/set_release_identifiers.py)')
        return
    good_urls = all(re.fullmatch(r'https://zenodo\.org/records/\d+/files/' + re.escape(r['file']) + r'\?download=1', r['url']) for r in dep)
    check(s, 'one release DOI throughout README.md, CITATION.cff and docs/external_data.md, and every download URL in its record',
          len(dois) == 1 and recs == dois and good_urls and all(d in texts[p] for p in texts for d in dois), (sorted(dois), sorted(recs)))


def sec_external(folder, w5):
    s = 'external'
    files = [p for p in Path(folder).rglob('*') if p.is_file()]
    found = {}
    for r in xa.load_register(ROOT):
        expected = xa.expected_members(ROOT, r)
        if not xa.has_container_hash(r) and expected is None:
            NOT_RUN.append(f"{r['file']}: third-party, no registered hash; not checkable")
            continue
        hit, conflicts = xa.locate(files, r, expected)
        named = any(f.name == r['file'] for f in files)
        if r['required'] != 'yes' and not hit and not conflicts and not named:
            NOT_RUN.append(f"optional {r['file']} not supplied")
            continue
        what = f"all {len(expected)} members by path and SHA-256" if expected is not None else 'SHA-256 and size'
        if conflicts:
            check(s, f"{r['file']}: no conflicting or incorrect copy present", False,
                  '; '.join(f"{f.name}: {pr[0]}" for f, pr in conflicts))
        check(s, f"{r['file']}: present and verified ({what})", hit is not None,
              'not found' if not hit and not conflicts else (f'found as {hit.name}' if hit and hit.name != r['file'] else ''))
        if expected is not None and not xa.has_container_hash(r):
            check(s, f"{r['file']}: container SHA-256 and size registered in EXTERNAL_FILES.csv", False,
                  f'measured {xa.sha_file(hit)}, {hit.stat().st_size} bytes' if hit else 'archive not yet assembled')
        if hit and not conflicts:
            found[r['file']] = hit
    w5z = found.get('W5_FINAL_MECHANISM_EVIDENCE.zip')
    if w5z:
        z = zipfile.ZipFile(w5z)
        bad = []
        for r in w5:
            c = json.loads(z.read(f"receipts/{r['id']}.json"))['core']
            if c['canonical_sha256'] != r['canonical'] or c['unserved_requests'] != r['unserved'] or c['completed_requests'] != r['completed']:
                bad.append(r['id'])
        check(s, 'W5 endpoint table equals all 7,248 W5 receipts', not bad, bad[:3])
        led = {r['execution_id']: r['receipt_sha256'] for r in rows('data/historical/historical_execution_seed_ledger.csv') if r['campaign'] == 'W5_confirmatory'}
        badl = [k for k, h in led.items() if hashlib.sha256(z.read(f'receipts/{k}.json')).hexdigest() != h]
        check(s, f'{len(led)} W5 ledger rows match the W5 receipts', len(led) == 7248 and not badl, badl[:3])
    w9z = found.get('W9_STEP06_EXPORT.zip')
    if w9z:
        z = zipfile.ZipFile(w9z)
        md = ROOT / 'experiments/w9_experiments_4_5/step06_metadata'
        bound = {j['job_id']: j for st in ('CONF_A', 'CONF_C') for j in json.loads((md / f'{st}_BOUND.json').read_text())}
        bad = []
        for jid, j in bound.items():
            rec = json.loads(z.read(f"{j['stage']}/receipts/{jid}.json"))
            if rec.get('job') != j or rec.get('archive_validated') is not True or not xa.HEX64.match(str(rec.get('archive_sha256', ''))):
                bad.append(jid)
        check(s, 'W9 receipts: job record equals the bound registry and archive validated, all 6,720', not bad and len(bound) == 6720, bad[:3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--external')
    ap.add_argument('--json')
    a = ap.parse_args()
    want = lambda x: not a.only or x in a.only
    before = {f: sha(ROOT / f) for f in files()}
    prov = sec_provenance() if want('provenance') else {r['path']: r for r in rows('provenance/FILE_PROVENANCE.csv')}
    if want('checksums'):
        sec_checksums()
    if want('manifests'):
        sec_manifests(prov)
    w5 = load_w5()
    if want('w5'):
        sec_w5(w5)
    t1d = sec_t1d() if want('t1d') else rows('data/t1d/endpoints.csv')
    w9 = sec_w9() if want('w9') else rows('data/w9/endpoints.csv')
    w4 = sec_w4() if want('w4') else rows('data/w4/w4_job_endpoints.csv')
    if want('ledger'):
        sec_ledger()
    if want('accounting'):
        sec_accounting(w5, t1d, w9, w4)
    if want('register'):
        sec_register()
    if want('tables'):
        sec_tables()
    if want('release'):
        sec_release()
    if a.external:
        sec_external(a.external, w5)
    else:
        NOT_RUN.append('external archives (no --external folder given)')
    after = {f: sha(ROOT / f) for f in files()}
    check('repository', f'{len(before)} files unchanged by the run', before == after)
    failed = [c for c in CHECKS if not c['passed']]
    print(f"\n{len(CHECKS) - len(failed)} of {len(CHECKS)} checks passed")
    for n in NOT_RUN:
        print('not run (not counted as passed):', n)
    print('ALL PASSED' if not failed else 'NOT ALL PASSED')
    if a.json:
        Path(a.json).write_text(json.dumps(dict(checks=CHECKS, not_run=NOT_RUN, passed=not failed), indent=2))
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
