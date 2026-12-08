#!/usr/bin/env python3
"""Check an audit bundle, and optionally the frozen master ZIP. Standard library only.

Corrected version (correction C-01 of the revision 4 addendum). The revision 4 checker
looped over the files present under master/ and so passed when a listed copy had been
deleted. This version compares exact sets and fails on anything missing, extra,
duplicated, resized or changed.

Checks without the master:
  1. FREEZE_RECORD.md gives the master ZIP hash and the master manifest hash.
  2. master/SHA256SUMS.txt has the recorded hash, unique entries, and 633 of them.
  3. REPOSITORY_INVENTORY.csv has unique paths and lists exactly the manifest's files
     plus SHA256SUMS.txt; every row's hash equals the manifest entry.
  4. The set of files under master/ equals the set of inventory rows marked
     in_audit_bundle=yes: no file missing, no file extra.
  5. Every copied file has the inventory's byte size and the manifest's SHA-256.
  6. AUDIT_SHA256SUMS.txt has unique entries and lists exactly the bundle's top-level
     files other than itself and master/, each with the right hash.
  7. Optionally (--bundle-manifest-sha256), AUDIT_SHA256SUMS.txt itself has the hash
     recorded outside the bundle (for revision 4: in the correction addendum).

With --master-zip PATH:
  8. The ZIP has the recorded SHA-256, and its file set equals the manifest's files plus
     SHA256SUMS.txt, each member with the manifest's hash.

Nothing is written. No simulation is run. Exit code 0 only if every check passes.
Usage: python verify_audit_bundle.py [--bundle DIR] [--master-zip ZIP]
                                     [--bundle-manifest-sha256 HEX]
"""
import argparse
import csv
import hashlib
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

PREFIX = 'ugv-port-placement-research/'
EXPECTED_MANIFEST_ENTRIES = 633


def sha(b):
    return hashlib.sha256(b).hexdigest()


def parse_sums(text, label, fails):
    out, names = {}, []
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m = re.fullmatch(r'([0-9a-f]{64})  (.+)', line)
        if not m:
            fails.append(f'{label}: malformed line {i}')
            continue
        names.append(m.group(2))
        out[m.group(2)] = m.group(1)
    for name, n in Counter(names).items():
        if n > 1:
            fails.append(f'{label}: duplicate entry {name}')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument('--master-zip', type=Path)
    ap.add_argument('--bundle-manifest-sha256')
    a = ap.parse_args()
    B = a.bundle.resolve()
    fails = []

    freeze = (B / 'FREEZE_RECORD.md').read_text()
    m1 = re.search(r'SHA-256 of the ZIP \| `([0-9a-f]{64})`', freeze)
    m2 = re.search(r'SHA-256 of `SHA256SUMS.txt` inside the master \| `([0-9a-f]{64})`', freeze)
    if not (m1 and m2):
        print('FAIL FREEZE_RECORD.md does not state both hashes')
        return 1
    zip_sha, sums_sha = m1.group(1), m2.group(1)
    print('1. freeze record read')

    sums_bytes = (B / 'master/SHA256SUMS.txt').read_bytes()
    if sha(sums_bytes) != sums_sha:
        fails.append('master/SHA256SUMS.txt does not match FREEZE_RECORD.md')
    sums = parse_sums(sums_bytes.decode(), 'master/SHA256SUMS.txt', fails)
    if len(sums) != EXPECTED_MANIFEST_ENTRIES:
        fails.append(f'master manifest has {len(sums)} entries, expected {EXPECTED_MANIFEST_ENTRIES}')
    print(f'2. master manifest: {len(sums)} entries')

    with open(B / 'REPOSITORY_INVENTORY.csv', newline='') as f:
        inv = list(csv.DictReader(f))
    paths = [r['path'] for r in inv]
    for p, n in Counter(paths).items():
        if n > 1:
            fails.append('inventory: duplicate path ' + p)
    if set(paths) != set(sums) | {'SHA256SUMS.txt'}:
        fails.append('inventory and master manifest list different files: '
                     f'{len(set(paths) - set(sums) - {"SHA256SUMS.txt"})} extra, {len(set(sums) - set(paths))} missing')
    for r in inv:
        if r['path'] != 'SHA256SUMS.txt' and sums.get(r['path']) != r['sha256']:
            fails.append('inventory hash differs from manifest: ' + r['path'])
        if r['in_audit_bundle'] not in ('yes', 'no'):
            fails.append('inventory: bad in_audit_bundle value for ' + r['path'])
    print(f'3. inventory: {len(inv)} rows')

    expected = {r['path']: r for r in inv if r['in_audit_bundle'] == 'yes'}
    present = {p.relative_to(B / 'master').as_posix() for p in (B / 'master').rglob('*') if p.is_file()}
    for p in sorted(set(expected) - present):
        fails.append('missing from bundle: master/' + p)
    for p in sorted(present - set(expected)):
        fails.append('unexpected file in bundle: master/' + p)
    print(f'4. copied files: {len(present)} present, {len(expected)} expected')

    for rel in sorted(present & set(expected)):
        data = (B / 'master' / rel).read_bytes()
        if len(data) != int(expected[rel]['bytes']):
            fails.append(f'size differs from inventory: master/{rel}')
        want = sums_sha if rel == 'SHA256SUMS.txt' else sums.get(rel)
        if sha(data) != want:
            fails.append('copy differs from master: master/' + rel)
    print('5. sizes and hashes of copies checked')

    own_bytes = (B / 'AUDIT_SHA256SUMS.txt').read_bytes()
    own = parse_sums(own_bytes.decode(), 'AUDIT_SHA256SUMS.txt', fails)
    top = {p.name for p in B.iterdir() if p.is_file()} - {'AUDIT_SHA256SUMS.txt'}
    if set(own) != top:
        fails.append(f'AUDIT_SHA256SUMS.txt does not list exactly the bundle files: '
                     f'missing {sorted(top - set(own))}, extra {sorted(set(own) - top)}')
    for name, digest in own.items():
        p = B / name
        if not p.is_file() or sha(p.read_bytes()) != digest:
            fails.append('bundle file changed or missing: ' + name)
    print(f'6. bundle self-manifest: {len(own)} entries')

    if a.bundle_manifest_sha256:
        if sha(own_bytes) != a.bundle_manifest_sha256.lower():
            fails.append('AUDIT_SHA256SUMS.txt differs from the externally recorded hash')
        print('7. self-manifest hash checked against the external record')
    else:
        print('7. skipped (pass --bundle-manifest-sha256 to check the self-manifest against its external record)')

    if a.master_zip:
        h = hashlib.sha256()
        with open(a.master_zip, 'rb') as f:
            for block in iter(lambda: f.read(1 << 20), b''):
                h.update(block)
        if h.hexdigest() != zip_sha:
            fails.append('master ZIP hash differs from FREEZE_RECORD.md')
        with zipfile.ZipFile(a.master_zip) as z:
            names = [n for n in z.namelist() if not n.endswith('/')]
            for n, c in Counter(names).items():
                if c > 1:
                    fails.append('master ZIP: duplicate member ' + n)
            want = {PREFIX + r for r in sums} | {PREFIX + 'SHA256SUMS.txt'}
            if set(names) != want:
                fails.append(f'master ZIP file set differs: {len(set(names) - want)} extra, {len(want - set(names))} missing')
            for rel, digest in sums.items():
                n = PREFIX + rel
                if n in names and sha(z.read(n)) != digest:
                    fails.append('master ZIP member differs: ' + rel)
            if PREFIX + 'SHA256SUMS.txt' in names and sha(z.read(PREFIX + 'SHA256SUMS.txt')) != sums_sha:
                fails.append('SHA256SUMS.txt in master ZIP differs from FREEZE_RECORD.md')
        print(f'8. master ZIP: hash and {len(sums)} members checked')
    else:
        print('8. skipped (pass --master-zip to check the full master)')

    for f in fails[:40]:
        print('FAIL', f)
    print('PASSED' if not fails else f'FAILED ({len(fails)} problems)')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
