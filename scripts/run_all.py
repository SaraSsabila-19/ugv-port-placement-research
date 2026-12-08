#!/usr/bin/env python3
"""Run every check in order and write results/verification/SUMMARY.json.

  1. verify_repository.py   file integrity and original manifests
  2. verify_campaigns.py    W1, W2, W3, Stress from receipts (original verifier)
  3. reproduce_w4.py        W4 from the frozen endpoint export (original R19 script)
  4. verify_recovered_evidence.py  UM inputs, UM static access, technical fixture
                            archive, C2 container, development records, and reruns of
                            original audit tools
  5. reproduce_summaries.py summary tables from receipts, endpoints and job exports

Correction C-05 (revision 4 addendum): "archive unchanged" is measured, not declared.
Every file under archive/ is hashed before the first step and after the last; any added,
removed or changed file, or any bytecode cache under archive/, fails the run. No script
here imports a simulator or a campaign runner, and none launches one; that statement is
recorded as a declaration, because a run cannot observe it directly.

Usage: python scripts/run_all.py
"""
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / 'archive'
STEPS = ['verify_repository.py', 'verify_campaigns.py', 'reproduce_w4.py', 'verify_recovered_evidence.py',
         'reproduce_summaries.py']


def versions():
    out = {'python': platform.python_version(), 'platform': platform.platform()}
    for mod in ['numpy', 'scipy', 'pandas', 'networkx', 'shapely', 'pyproj']:
        try:
            out[mod] = __import__(mod).__version__
        except Exception as e:  # report, do not hide
            out[mod] = f'not available ({e.__class__.__name__})'
    return out


def snapshot(root):
    """SHA-256 of every file under root, keyed by relative path."""
    snap = {}
    for p in sorted(root.rglob('*')):
        if p.is_file():
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for block in iter(lambda: f.read(1 << 20), b''):
                    h.update(block)
            snap[p.relative_to(root).as_posix()] = h.hexdigest()
    return snap


def compare(before, after):
    return dict(added=sorted(set(after) - set(before)),
                removed=sorted(set(before) - set(after)),
                changed=sorted(k for k in set(before) & set(after) if before[k] != after[k]))


def main():
    before = snapshot(ARCH)
    results = []
    for s in STEPS:
        t0 = time.time()
        proc = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts' / s)], cwd=ROOT,
                              capture_output=True, text=True)
        results.append(dict(step=s, returncode=proc.returncode, passed=proc.returncode == 0,
                            seconds=round(time.time() - t0, 1)))
        print(f"{'PASS' if proc.returncode == 0 else 'FAIL'}  {s}  ({results[-1]['seconds']} s)")
        print(proc.stdout.rstrip())
        if proc.returncode != 0:
            print(proc.stderr[-2000:])
    after = snapshot(ARCH)
    diff = compare(before, after)
    caches = sorted(str(p.relative_to(ROOT)) for p in ARCH.rglob('__pycache__'))
    archive_ok = not any(diff.values()) and not caches

    exceptions = []
    sp = ROOT / 'results/verification/summary_reproduction.json'
    if sp.is_file():
        exceptions = json.loads(sp.read_text()).get('exceptions', [])
    not_run = {}
    rp = ROOT / 'results/verification/recovered_evidence.json'
    if rp.is_file():
        not_run = json.loads(rp.read_text()).get('not_run', {})

    summary = dict(
        steps=results,
        archive_check=dict(files_hashed=len(before), unchanged=archive_ok, bytecode_caches=caches, **diff),
        exceptions_not_in_pass_decision=exceptions,
        checks_not_run=not_run,
        all_passed=all(r['passed'] for r in results) and archive_ok,
        environment=versions(),
        simulations_launched_declared=0,
        declaration=('No script in scripts/ imports a simulator or campaign runner, and none launches one. '
                     'Original tools run read-only on temporary copies.'),
    )
    out = ROOT / 'results/verification'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'SUMMARY.json').write_text(json.dumps(summary, indent=2))
    print(f"archive: {len(before)} files hashed before and after; "
          f"{'unchanged' if archive_ok else 'CHANGED ' + json.dumps({**diff, 'caches': caches})}")
    for e in exceptions:
        print(f"exception reported, not in pass decision: {e['table']}")
    for k, why in not_run.items():
        print(f"not run (not counted as passed): {k}: {why}")
    print('ALL PASSED' if summary['all_passed'] else 'NOT ALL PASSED')
    return 0 if summary['all_passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
