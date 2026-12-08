#!/usr/bin/env python3
"""Negative-control tests for the verification scripts. Standard library only.

Each test copies the repository (without .git) to a temporary folder, damages the copy
in one specific way, and checks that the relevant script now fails. A baseline test
checks that the undamaged copy passes. The repository itself is never modified.

Covers the corrections of the revision 4 addendum (audit/CORRECTION_ADDENDUM_rev4.md):
  C-03 campaign step fails when the archived C2 record disagrees
  C-04 W4 step fails when an expected reference output is missing
  C-05 archive snapshot detects added, removed and changed files
  C-06 summary step lists the sensitivity exception by name
plus integrity checks of verify_repository.py (deleted file, altered byte, tampered
edition exclusion register). Tests of the audit-bundle checker (C-01) need the revision 4
audit bundle, which is not part of this repository; their recorded results are in
audit/correction_tests/.

Usage: python tests/run_negative_controls.py      (about 1 to 2 minutes)
Writes nothing inside the repository.
"""
import csv
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, '-B']
RESULTS = []


def copy_repo(tmp, name):
    dst = Path(tmp) / name
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns('.git', '__pycache__'))
    return dst


def run(repo, script, *args):
    r = subprocess.run(PY + [str(repo / 'scripts' / script), *args], cwd=repo, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)[-600:]


def check(name, expect_pass, rc, detail=''):
    ok = (rc == 0) == expect_pass
    RESULTS.append(dict(test=name, expected='pass' if expect_pass else 'fail',
                        observed='pass' if rc == 0 else 'fail', ok=ok, detail=detail.strip().splitlines()[-1:] if detail else []))
    print(f"{'ok  ' if ok else 'FAIL'} {name}: expected {'pass' if expect_pass else 'fail'}, got {'pass' if rc == 0 else 'fail'}")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = copy_repo(tmp, 'baseline')
        rc, out = run(base, 'verify_repository.py')
        check('baseline: verify_repository.py on an undamaged copy', True, rc, out)

        r = copy_repo(tmp, 'deleted_file')
        (r / 'archive/C2_reproducibility_v1/campaigns/W2/protocol.json').unlink()
        rc, out = run(r, 'verify_repository.py')
        check('verify_repository.py: archived file deleted', False, rc, out)
        shutil.rmtree(r)

        r = copy_repo(tmp, 'altered_byte')
        p = r / 'archive/C2_reproducibility_v1/campaigns/W3/final_analysis_v1.json'
        b = bytearray(p.read_bytes())
        b[-2] = (b[-2] + 1) % 256
        p.write_bytes(bytes(b))
        rc, out = run(r, 'verify_repository.py')
        check('verify_repository.py: one byte of an archived file altered', False, rc, out)
        shutil.rmtree(r)

        r = copy_repo(tmp, 'edition_register')
        rows = list(csv.DictReader(open(r / 'EDITION_EXCLUSIONS.csv', newline='')))
        rows[0]['sha256'] = '0' * 64
        with open(r / 'EDITION_EXCLUSIONS.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        rc, out = run(r, 'verify_repository.py')
        check('verify_repository.py: edition exclusion register hash tampered', False, rc, out)
        shutil.rmtree(r)

        r = copy_repo(tmp, 'campaign_record')
        p = r / 'archive/C2_reproducibility_v1/evidence/campaign_verification.jsonl'
        recs = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        for x in recs:
            if x['campaign'] == 'W2':
                x['numeric_values'] += 1
        p.write_text('\n'.join(json.dumps(x) for x in recs) + '\n')
        rc, out = run(r, 'verify_campaigns.py', 'W2')
        check('C-03 verify_campaigns.py: archived C2 record disagrees', False, rc, out)
        shutil.rmtree(r)

        r = copy_repo(tmp, 'w4_reference')
        (r / 'archive/packages/R19_Cross_Network_Results_v1/results/seed_contrasts.csv').unlink()
        rc, out = run(r, 'reproduce_w4.py')
        check('C-04 reproduce_w4.py: expected reference output missing', False, rc, out)
        shutil.rmtree(r)

        spec = importlib.util.spec_from_file_location('run_all_mod', ROOT / 'scripts/run_all.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        t = Path(tmp) / 'snap'
        t.mkdir()
        (t / 'a').write_text('a')
        (t / 'b').write_text('b')
        before = mod.snapshot(t)
        (t / 'a').write_text('A')
        (t / 'b').unlink()
        (t / 'c').write_text('c')
        d = mod.compare(before, mod.snapshot(t))
        check('C-05 run_all.py snapshot: detects added, removed and changed files',
              True, 0 if d == dict(added=['c'], removed=['b'], changed=['a']) else 1)

        rc, out = run(base, 'reproduce_summaries.py')
        rep = json.loads((base / 'results/verification/summary_reproduction.json').read_text())
        named = [e['table'] for e in rep.get('exceptions', [])]
        check('C-06 reproduce_summaries.py: passes and names the sensitivity exception',
              True, 0 if rc == 0 and named == ['TableS05_robustness.csv (receipt-derived input)'] else 1, out)

    ok = all(x['ok'] for x in RESULTS)
    print(f"{sum(x['ok'] for x in RESULTS)} of {len(RESULTS)} negative-control tests gave the expected outcome")
    print(json.dumps(dict(results=RESULTS, all_ok=ok), indent=2) if '--json' in sys.argv else '')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
