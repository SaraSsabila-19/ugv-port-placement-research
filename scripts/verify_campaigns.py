#!/usr/bin/env python3
"""Run the original offline verifier on W1, W2, W3 and Stress.

The original tool (archive/C2_reproducibility_v1/tools/verify_campaign.py) is not
modified. It is run against a temporary copy of the C2 deposit so that nothing in
archive/ can be touched (for example by Python bytecode caches).

What the original verifier checks for each campaign: the protocol -> checksum ->
completion -> analysis hash chain, every protocol fingerprint, every receipt hash,
job identity, trial-seed assignment, canonical pairing, receipt-level backend
hashes, and a full recomputation of the archived analysis compute functions,
compared with final_analysis_v1.json at rel 1e-9 / abs 1e-8.

What it does not check: raw per-run result folders (never supplied), fresh
simulation replay, or the original VM environment.

Usage: python scripts/verify_campaigns.py [W1 W2 W3 Stress]
Writes: results/verification/campaign_verification.jsonl and .json
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C2 = ROOT / 'archive/C2_reproducibility_v1'
CAMPAIGNS = sys.argv[1:] or ['W1', 'W2', 'W3', 'Stress']


def main():
    out = ROOT / 'results/verification'
    out.mkdir(parents=True, exist_ok=True)
    rows, failures = [], []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / 'C2'
        shutil.copytree(C2, work)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        for name in CAMPAIGNS:
            proc = subprocess.run([sys.executable, '-B', str(work / 'tools/verify_campaign.py'), name],
                                  cwd=tmp, env=env, capture_output=True, text=True)
            if proc.returncode == 0:
                row = json.loads(proc.stdout.strip().splitlines()[-1])
                row['status'] = 'passed'
            else:
                row = dict(campaign=name, status='failed', stderr_tail=proc.stderr[-2000:])
                failures.append(name)
            rows.append(row)
            print(json.dumps(row))
    # Correction C-03 (revision 4 addendum): agreement with the archived C2 record is part
    # of the pass decision. Every campaign run must have an archived record, and every field
    # of that record must be present in the new output and equal to it.
    original = [json.loads(l) for l in (C2 / 'evidence/campaign_verification.jsonl').read_text().splitlines() if l.strip()]
    by_name = {}
    for r in original:
        if r['campaign'] in by_name:
            failures.append(f"archived record lists {r['campaign']} twice")
        by_name[r['campaign']] = r
    agreement = {}
    for r in rows:
        o = by_name.get(r['campaign'])
        if o is None:
            failures.append(f"{r['campaign']}: no archived C2 record to compare with")
            continue
        if r['status'] != 'passed':
            continue
        fields = {k: (k in r and o[k] == r[k]) for k in o}
        agreement[r['campaign']] = fields
        bad = [k for k, ok in fields.items() if not ok]
        if bad:
            failures.append(f"{r['campaign']}: differs from archived C2 record in {bad}")
    (out / 'campaign_verification.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
    (out / 'campaign_verification.json').write_text(json.dumps(dict(
        campaigns=rows,
        agreement_with_archived_C2_record=agreement,
        failures=failures,
        passed=not failures,
        scope='Receipt-based numerical reproduction. No simulation was run. Raw result folders are not part of the evidence.',
    ), indent=2))
    for f in failures:
        print('FAIL', f)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
