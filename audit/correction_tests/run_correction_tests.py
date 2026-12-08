#!/usr/bin/env python3
"""Tests for the revision 4 corrections. Every test works on scratch copies extracted from
the frozen ZIPs; the frozen master and audit ZIPs are only read.

Usage:
  python run_correction_tests.py --master-zip ugv-port-placement-research_master_rev4.zip \
      --audit-zip ugv-port-placement-research_audit_rev4.zip --patched ../patched --work /tmp/corrtests

Each case records the old tool's outcome and the corrected tool's outcome on the same input.
Writes <work>/correction_test_results.json and prints a table.
"""
import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--master-zip', type=Path, required=True)
ap.add_argument('--audit-zip', type=Path, required=True)
ap.add_argument('--patched', type=Path, required=True)
ap.add_argument('--work', type=Path, required=True)
a = ap.parse_args()
W = a.work.resolve()
W.mkdir(parents=True, exist_ok=True)
P = a.patched.resolve()
PY = [sys.executable, '-I', '-B']
results = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)[-1500:]


def record(group, case, expect_new_pass, old_rc, new_rc, note=''):
    ok = (new_rc == 0) == expect_new_pass
    results.append(dict(group=group, case=case, old_exit=old_rc, new_exit=new_rc,
                        expected_new=('pass' if expect_new_pass else 'fail'), test_passed=ok, note=note))


def fresh(zip_path, name):
    d = W / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(d)
    return d


# ---------------- C-01 audit-bundle checker ----------------
base = fresh(a.audit_zip, 'audit_base') / 'ugv-port-placement-research_audit'
audit_sha_rec = sha(base / 'AUDIT_SHA256SUMS.txt')
NEWCHK = P / 'audit_bundle/verify_audit_bundle.py'


def audit_case(case, mutate, expect_pass, with_master=False, ext_sha=None):
    d = fresh(a.audit_zip, 'audit_' + case.replace(' ', '_')) / 'ugv-port-placement-research_audit'
    mutate(d)
    old_rc, _ = run(PY + [str(d / 'verify_audit_bundle.py')] + (['--master-zip', str(a.master_zip)] if with_master else []))
    args = ['--bundle', str(d), '--bundle-manifest-sha256', ext_sha or audit_sha_rec]
    if with_master:
        args += ['--master-zip', str(a.master_zip)]
    new_rc, out = run(PY + [str(NEWCHK)] + args)
    record('C-01 audit checker', case, expect_pass, old_rc, new_rc, out.strip().splitlines()[-1] if out.strip() else '')


def append(p, text):
    with open(p, 'a') as f:
        f.write(text)


def drop_inventory_row(d, path):
    lines = (d / 'REPOSITORY_INVENTORY.csv').read_text().splitlines(keepends=True)
    (d / 'REPOSITORY_INVENTORY.csv').write_text(''.join(l for l in lines if not l.startswith(path + ',')))


def dup_inventory_row(d, path):
    lines = (d / 'REPOSITORY_INVENTORY.csv').read_text().splitlines(keepends=True)
    row = [l for l in lines if l.startswith(path + ',')][0]
    (d / 'REPOSITORY_INVENTORY.csv').write_text(''.join(lines) + row)


audit_case('unchanged bundle with master ZIP', lambda d: None, True, with_master=True)
audit_case('deleted copy (master/README.md)', lambda d: (d / 'master/README.md').unlink(), False)
audit_case('deleted copy (master/scripts/run_all.py)', lambda d: (d / 'master/scripts/run_all.py').unlink(), False)
audit_case('unexpected file under master/', lambda d: (d / 'master/EXTRA.txt').write_text('x'), False)
audit_case('modified copy (master/PROVENANCE.csv)', lambda d: append(d / 'master/PROVENANCE.csv', ' '), False)
audit_case('inventory row removed', lambda d: drop_inventory_row(d, 'README.md'), False)
audit_case('inventory row duplicated', lambda d: dup_inventory_row(d, 'README.md'), False)
audit_case('unlisted top-level file', lambda d: (d / 'NOTES.txt').write_text('x'), False)
audit_case('self-manifest entry duplicated',
           lambda d: append(d / 'AUDIT_SHA256SUMS.txt', (d / 'AUDIT_SHA256SUMS.txt').read_text().splitlines()[0] + '\n'), False)
audit_case('self-manifest does not match external hash', lambda d: None, False, ext_sha='0' * 64)

# ---------------- pipeline corrections on scratch masters ----------------
master_base = fresh(a.master_zip, 'master_base') / 'ugv-port-placement-research'


def scratch(name):
    d = W / name
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(master_base, d)
    return d


def overlay(repo):
    for f in (P / 'scripts').iterdir():
        shutil.copy2(f, repo / 'scripts' / f.name)


# C-04: W4 step with one archived reference removed
r = scratch('w4_missing_reference')
(r / 'archive/packages/R19_Cross_Network_Results_v1/results/seed_contrasts.csv').unlink()
old_rc, _ = run(PY + [str(r / 'scripts/reproduce_w4.py')], cwd=r)
overlay(r)
new_rc, out = run(PY + [str(r / 'scripts/reproduce_w4.py')], cwd=r)
record('C-04 W4 expected outputs', 'archived seed_contrasts.csv removed', False, old_rc, new_rc)

# C-03: campaign step when the archived record disagrees
r = scratch('campaign_record_disagrees')
p = r / 'archive/C2_reproducibility_v1/evidence/campaign_verification.jsonl'
rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
for x in rows:
    if x['campaign'] == 'W2':
        x['numeric_values'] += 1
p.write_text('\n'.join(json.dumps(x) for x in rows) + '\n')
old_rc, _ = run(PY + [str(r / 'scripts/verify_campaigns.py'), 'W2'], cwd=r)
overlay(r)
new_rc, out = run(PY + [str(r / 'scripts/verify_campaigns.py'), 'W2'], cwd=r)
record('C-03 campaign agreement', 'archived C2 record altered for W2', False, old_rc, new_rc)

# C-05: archive snapshot detects a change (unit test of the corrected helper)
spec = importlib.util.spec_from_file_location('run_all_fixed', P / 'scripts/run_all.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
t = W / 'snapshot_test'
if t.exists():
    shutil.rmtree(t)
t.mkdir()
(t / 'a.txt').write_text('a')
(t / 'b.txt').write_text('b')
before = mod.snapshot(t)
(t / 'a.txt').write_text('A')
(t / 'b.txt').unlink()
(t / 'c.txt').write_text('c')
d = mod.compare(before, mod.snapshot(t))
ok = d == dict(added=['c.txt'], removed=['b.txt'], changed=['a.txt'])
results.append(dict(group='C-05 archive check', case='snapshot detects added, removed and changed files',
                    old_exit=None, new_exit=0 if ok else 1, expected_new='pass', test_passed=ok,
                    note='the revision 4 run_all.py had no such check'))

# Full corrected suite on an unmodified scratch master
r = scratch('full_corrected_run')
overlay(r)
rc, out = run(PY + [str(r / 'scripts/run_all.py')], cwd=r)
summ = json.loads((r / 'results/verification/SUMMARY.json').read_text())
tables = sorted(p.name for p in (master_base / 'results/tables').iterdir())
same = {n: (r / 'results/tables' / n).read_bytes() == (master_base / 'results/tables' / n).read_bytes() for n in tables}
results.append(dict(group='Full corrected suite', case='unmodified scratch master, corrected scripts',
                    old_exit=None, new_exit=rc, expected_new='pass',
                    test_passed=(rc == 0 and summ['archive_check']['unchanged'] and all(same.values())),
                    note=f"archive files hashed {summ['archive_check']['files_hashed']}, unchanged "
                         f"{summ['archive_check']['unchanged']}; result tables identical to frozen master "
                         f"{sum(same.values())}/{len(same)}; exceptions reported "
                         f"{[e['table'] for e in summ['exceptions_not_in_pass_decision']]}"))
shutil.copy2(r / 'results/verification/SUMMARY.json', W / 'full_corrected_run_SUMMARY.json')
shutil.copy2(r / 'results/verification/summary_reproduction.json', W / 'full_corrected_run_summary_reproduction.json')

# The frozen ZIPs were only read
results.append(dict(group='Frozen inputs', case='master and audit ZIP hashes after all tests',
                    old_exit=None, new_exit=0, expected_new='pass',
                    test_passed=(sha(a.master_zip) == '59b8ac4b9ae3c087f96e34eead3b55157d31e6ff43be8784b372b4c080dc251d'
                                 and sha(a.audit_zip) == 'f3edaca4677c221532d56b1b3fd1abd901f1d0406a51aad293a3de541536eb77'),
                    note='SHA-256 recomputed after the tests'))

(W / 'correction_test_results.json').write_text(json.dumps(dict(results=results,
                                                                 all_tests_passed=all(x['test_passed'] for x in results),
                                                                 audit_self_manifest_sha256=audit_sha_rec), indent=2))
for x in results:
    print(f"{'ok ' if x['test_passed'] else 'BAD'} | {x['group']:<26} | {x['case']:<48} | old {x['old_exit']} | new {x['new_exit']} (expect {x['expected_new']})")
print('ALL TESTS PASSED' if all(x['test_passed'] for x in results) else 'SOME TESTS FAILED')
sys.exit(0 if all(x['test_passed'] for x in results) else 1)
