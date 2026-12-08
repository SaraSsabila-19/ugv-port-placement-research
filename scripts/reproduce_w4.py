#!/usr/bin/env python3
"""Re-run the original R19 W4 endpoint reconciliation in a temporary copy.

archive/packages/R19_Cross_Network_Results_v1/reproduce.py reads only the files in
its own evidence/ folder (the W4 endpoint export, the frozen W4 completion report
and analysis, the release record, the W2 final analysis and the historical seed
registry). It checks fingerprints and linkage, all 3,072 receipt hashes against
the completion report, seed isolation, matched workloads and aggregate totals, and
recomputes the six intervals and the cell means. It then writes CSV tables.

This wrapper runs it on a temporary copy and compares each regenerated CSV with the
archived copy in the package's results/ folder, numerically at abs 1e-10.

Limit: the endpoint export is the evidence. Raw W4 receipt payloads stayed on the
original VM and are not in this repository, so the endpoint values themselves
cannot be re-derived from simulation output here.

Usage: python scripts/reproduce_w4.py
Writes: results/verification/w4_reproduction.json
"""
import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'archive/packages/R19_Cross_Network_Results_v1'
# Correction C-04 (revision 4 addendum): an explicit expected set. Every file must exist in
# the archived results and be regenerated; the CSVs must agree numerically and
# verification.json byte for byte. A missing reference is a failure, not a skipped check.
EXPECTED_CSV = ['absolute_cell_means.csv', 'cross_network_contrasts.csv', 'descriptive_strata.csv',
                'historical_seed_inventory.csv', 'seed_contrasts.csv']
EXPECTED_EXACT = ['verification.json']


def same_csv(a, b):
    ra = list(csv.DictReader(open(a, newline='')))
    rb = list(csv.DictReader(open(b, newline='')))
    if len(ra) != len(rb) or (ra and list(ra[0]) != list(rb[0])):
        return False, 'shape or header differs', 0.0
    worst = 0.0
    for x, y in zip(ra, rb):
        for k in x:
            if x[k] == y[k]:
                continue
            try:
                fx, fy = float(x[k]), float(y[k])
            except ValueError:
                return False, f'value differs in {k}', worst
            worst = max(worst, abs(fx - fy))
            if not math.isclose(fx, fy, rel_tol=0, abs_tol=1e-10):
                return False, f'{k}: {x[k]} vs {y[k]}', worst
    return True, '', worst


def main():
    out = ROOT / 'results/verification'
    out.mkdir(parents=True, exist_ok=True)
    report = dict(script='archive/packages/R19_Cross_Network_Results_v1/reproduce.py (original, unmodified)')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / 'R19'
        shutil.copytree(PKG, work, ignore=shutil.ignore_patterns('results'))
        proc = subprocess.run([sys.executable, '-B', str(work / 'reproduce.py')], cwd=tmp,
                              capture_output=True, text=True)
        report['returncode'] = proc.returncode
        report['stdout_tail'] = proc.stdout[-1500:]
        if proc.returncode != 0:
            report['stderr_tail'] = proc.stderr[-2000:]
        tables = {}
        for name in EXPECTED_CSV + EXPECTED_EXACT:
            ref, new = PKG / 'results' / name, work / 'results' / name
            if not ref.is_file():
                tables[name] = dict(match=False, detail='archived reference missing')
            elif not new.is_file():
                tables[name] = dict(match=False, detail='not regenerated')
            elif name in EXPECTED_EXACT:
                same = ref.read_bytes() == new.read_bytes()
                tables[name] = dict(match=same, detail='' if same else 'bytes differ', comparison='byte-identical')
            else:
                ok, detail, worst = same_csv(ref, new)
                tables[name] = dict(match=ok, detail=detail, max_abs_difference=worst, comparison='numeric, abs 1e-10')
        extra_ref = sorted({p.name for p in (PKG / 'results').iterdir()} - set(EXPECTED_CSV + EXPECTED_EXACT))
        extra_new = sorted({p.name for p in (work / 'results').iterdir()} - set(EXPECTED_CSV + EXPECTED_EXACT)) \
            if (work / 'results').is_dir() else []
        if extra_ref or extra_new:
            tables['(unexpected files)'] = dict(match=False, detail=f'archived {extra_ref}, regenerated {extra_new}')
        report['tables'] = tables
        if (work / 'results/verification.json').exists():
            report['regenerated_verification'] = json.loads((work / 'results/verification.json').read_text())
    report['passed'] = (report['returncode'] == 0 and len(report['tables']) >= len(EXPECTED_CSV + EXPECTED_EXACT)
                        and all(t['match'] for t in report['tables'].values()))
    report['scope'] = ('Endpoint-level reproduction of W4 from the frozen export. '
                       'Raw W4 run folders and receipt payloads are not available.')
    (out / 'w4_reproduction.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ['returncode', 'passed']}))
    for k, v in report['tables'].items():
        print(k, 'match' if v['match'] else 'MISMATCH ' + v['detail'])
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
