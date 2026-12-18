#!/usr/bin/env python3
"""Assemble the two W9 deposit archives from the original files, strictly and reproducibly.

  W9_STEP06_EXPORT.zip                   the 6,720 receipts CONF-A/receipts/*.json, CONF-C/receipts/*.json
  W9_v0.3_FROZEN_RELEASE_REMAINDER.zip   the 25 release files not included in the repository

Each member must be found at its manifest path under one of the given source folders, with the
SHA-256 listed in provenance/ORIGINAL_MANIFEST_COVERAGE.csv. The script stops, and writes no
archive, if any member is missing or altered, if two source folders hold different bytes for the
same member (a conflicting duplicate), or if a receipts folder holds a file the manifest does not
name (unexpected content). Archives are written as uncompressed ZIPs with members in sorted order,
a fixed timestamp and fixed permissions, so the same files always give the same bytes. Each
archive is then checked with verification/external_archives.py, and its SHA-256 and size are
written to W9_ASSEMBLY_RECORD.json for entry in provenance/EXTERNAL_FILES.csv
(see provenance/build/set_release_identifiers.py).

Usage:
  python -I provenance/build/assemble_w9_archives.py --step06 DIR [--step06 DIR ...]
         --release DIR [--release DIR ...] --out DIR
DIR for --step06 is a STEP06 output folder holding CONF-A/ and CONF-C/; DIR for --release is
the W9 v0.3 frozen release folder. Source folders are only read.
"""
import argparse
import hashlib
import json
import platform
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'verification'))
import external_archives as xa  # noqa: E402

FIXED_TIME = (2026, 12, 18, 0, 0, 0)
ARCHIVES = {'W9_STEP06_EXPORT.zip': 'step06', 'W9_v0.3_FROZEN_RELEASE_REMAINDER.zip': 'release'}


def gather(name, roots, expected):
    errors, chosen = [], {}
    for path, want in sorted(expected.items()):
        copies = {}
        for root in roots:
            f = Path(root) / path
            if f.is_symlink():
                errors.append(f'{path}: {f} is a symbolic link')
            elif f.is_file():
                copies[f] = xa.sha_file(f)
        if not copies:
            errors.append(f'{path}: missing from every source folder')
            continue
        if len(set(copies.values())) > 1:
            errors.append(f'{path}: conflicting duplicates ' + ', '.join(f'{f} ({h[:12]}...)' for f, h in copies.items()))
            continue
        f, h = next(iter(copies.items()))
        if h != want:
            errors.append(f'{path}: SHA-256 {h[:12]}... differs from the manifest {want[:12]}...')
            continue
        chosen[path] = f
    if ARCHIVES[name] == 'step06':
        folders = {str(Path(p).parent) for p in expected}
        for root in roots:
            for d in folders:
                for f in sorted((Path(root) / d).glob('*')):
                    rel = f.relative_to(root).as_posix()
                    if rel not in expected:
                        errors.append(f'{rel}: unexpected file in a receipts folder of {root}')
    return chosen, errors


def write_zip(dest, chosen):
    part = dest.with_name(dest.name + '.part')
    with zipfile.ZipFile(part, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        for path in sorted(chosen):
            zi = zipfile.ZipInfo(path, date_time=FIXED_TIME)
            zi.compress_type = zipfile.ZIP_STORED
            zi.create_system = 3
            zi.external_attr = 0o100644 << 16
            z.writestr(zi, chosen[path].read_bytes())
    part.replace(dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--step06', action='append', default=[])
    ap.add_argument('--release', action='append', default=[])
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    reg = {r['file']: r for r in xa.load_register(ROOT)}
    record, failed = {'python': platform.python_version(), 'archives': {}}, False
    for name, kind in ARCHIVES.items():
        roots = a.step06 if kind == 'step06' else a.release
        expected = xa.expected_members(ROOT, reg[name])
        if not roots:
            print(f'{name}: no --{kind} folder given; not assembled')
            failed = True
            continue
        chosen, errors = gather(name, roots, expected)
        if errors:
            failed = True
            print(f'{name}: NOT ASSEMBLED, {len(errors)} problems')
            for e in errors[:20]:
                print('  ', e)
            if len(errors) > 20:
                print(f'   ... and {len(errors) - 20} more')
            continue
        dest = out / name
        write_zip(dest, chosen)
        problems = xa.verify_members(dest, expected)
        if problems:
            failed = True
            dest.unlink()
            print(f'{name}: written archive failed its own check: {problems}')
            continue
        h, n = xa.sha_file(dest), dest.stat().st_size
        record['archives'][name] = {'sha256': h, 'bytes': n, 'members': len(expected),
                                    'member_list_sha256': hashlib.sha256(json.dumps(sorted(expected.items())).encode()).hexdigest()}
        print(f'{name}: {len(expected)} members verified; SHA-256 {h}; {n} bytes')
    (out / 'W9_ASSEMBLY_RECORD.json').write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
    print('record written to', out / 'W9_ASSEMBLY_RECORD.json')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
