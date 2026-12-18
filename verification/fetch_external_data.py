#!/usr/bin/env python3
"""Fetch the externally hosted archives into external_data/ and verify them strictly.

Sources:
  --from DIR   copy from a local folder; archives are found by content, under any file name
  --download   download each archive from the URL in provenance/EXTERNAL_FILES.csv
Every archive is checked with verification/external_archives.py before it is kept: its
SHA-256 and size where registered, and, for archives with a member list, every member by path
and SHA-256 with nothing missing, altered, duplicated or added. A file is written under a
temporary name, checked again, and only then renamed; anything that fails is deleted. A name
alone never makes a file acceptable. Afterwards run
  python verification/verify_all.py --external external_data
external_data/ is ignored by Git.

Usage: python verification/fetch_external_data.py (--from DIR | --download) [--all] [--out DIR]
Only archives marked required=yes are fetched unless --all is given.
Exit status 0 only if every selected archive was obtained and verified.
"""
import argparse
import shutil
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import external_archives as xa  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def keep(src, dest, row, expected):
    part = dest.with_name(dest.name + '.part')
    part.unlink(missing_ok=True)
    try:
        shutil.copyfile(src, part)
        problems = xa.verify_archive(part, row, expected)
        if problems:
            return problems
        part.replace(dest)
        return []
    finally:
        part.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--from', dest='src')
    g.add_argument('--download', action='store_true')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--out', default=str(ROOT / 'external_data'))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    reg = [r for r in xa.load_register(ROOT) if r['required'] == 'yes' or a.all]
    local = sorted(p for p in Path(a.src).rglob('*') if p.is_file()) if a.src else []
    failed = []
    for r in reg:
        dest = out / r['file']
        expected = xa.expected_members(ROOT, r)
        if not xa.has_container_hash(r) and expected is None:
            print(f"skipped {r['file']}: no registered hash or member list, so it cannot be verified (obtain it from its own record)")
            if r['required'] == 'yes':
                failed.append((r['file'], 'cannot be verified'))
            continue
        if dest.exists():
            problems = xa.verify_archive(dest, r, expected)
            if not problems:
                print(f"ok {r['file']} (already present and verified)")
                continue
            dest.unlink()
            print(f"removed {dest.name} from {out}: {problems[0]}")
        if a.src:
            hit, conflicts = xa.locate(local, r, expected)
            for f, problems in conflicts:
                print(f"rejected {f}: {'; '.join(problems)}")
            if not hit:
                failed.append((r['file'], 'no file in the source folder passes verification'))
                continue
            problems = keep(hit, dest, r, expected)
        elif r['url']:
            tmp = out / (r['file'] + '.download')
            try:
                print('downloading', r['file'], 'from', r['url'])
                with urllib.request.urlopen(r['url']) as resp, open(tmp, 'wb') as fh:
                    shutil.copyfileobj(resp, fh)
                problems = keep(tmp, dest, r, expected)
            except OSError as e:
                problems = [f'download failed ({e})']
            finally:
                tmp.unlink(missing_ok=True)
        else:
            failed.append((r['file'], 'no download URL in EXTERNAL_FILES.csv yet'))
            continue
        if problems:
            failed.append((r['file'], '; '.join(problems)))
            continue
        how = 'SHA-256 and size match' if xa.has_container_hash(r) else 'members verified; container SHA-256 not yet registered: ' + xa.sha_file(dest)
        if expected is not None and xa.has_container_hash(r):
            how += f'; all {len(expected)} members verified'
        print(f"ok {r['file']} ({how})")
    for f, why in failed:
        print('MISSING', f, '-', why)
    print(f"\n{len(reg) - len(failed)} of {len(reg)} selected archives obtained and verified")
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
