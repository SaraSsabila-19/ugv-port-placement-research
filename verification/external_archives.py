"""Strict checks for the externally hosted archives, shared by verify_all.py,
fetch_external_data.py, run_negative_controls.py and provenance/build/assemble_w9_archives.py.

An archive is accepted only if
  - its SHA-256 and size equal the values in provenance/EXTERNAL_FILES.csv, where recorded, and
  - for archives with a member list, it is a readable ZIP whose members are exactly the listed
    paths, each once, each with the listed SHA-256: no member missing, altered, duplicated,
    renamed, added, encrypted, linked or stored under an unsafe path.
A file under the expected name that fails is reported as a conflict, never skipped silently.
Nothing here writes to the repository.
"""
import csv
import hashlib
import re
import stat
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

HEX64 = re.compile(r'^[0-9a-f]{64}$')
MAX_LISTED = 5


def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def load_register(root):
    return read_csv(Path(root) / 'provenance/EXTERNAL_FILES.csv')


def has_container_hash(row):
    return bool(HEX64.match(row.get('sha256', '')))


def expected_members(root, row):
    """Member path -> SHA-256 for archives checked member by member; None otherwise."""
    spec = row.get('members', '').strip()
    if not spec:
        return None
    kind, _, ref = spec.partition(':')
    root = Path(root)
    if kind == 'list':
        rows = read_csv(root / ref)
        pairs = [(r['member'], r['sha256']) for r in rows]
    elif kind == 'coverage':
        rows = read_csv(root / 'provenance/ORIGINAL_MANIFEST_COVERAGE.csv')
        pairs = [(r['member'], r['sha256']) for r in rows if r['status'] == 'held_externally' and r['location'] == ref]
    else:
        raise ValueError(f'unknown member specification {spec!r} for {row["file"]}')
    paths = [p for p, _ in pairs]
    if not pairs or len(set(paths)) != len(paths) or not all(HEX64.match(h) for _, h in pairs):
        raise ValueError(f'member specification {spec!r} for {row["file"]} is empty, duplicated or malformed')
    return dict(pairs)


def _listed(items):
    items = sorted(items)
    more = f' and {len(items) - MAX_LISTED} more' if len(items) > MAX_LISTED else ''
    return ', '.join(items[:MAX_LISTED]) + more


def unsafe_name(name):
    p = PurePosixPath(name)
    return (not name or name.startswith('/') or '\\' in name or re.match(r'^[A-Za-z]:', name) is not None
            or any(part in ('..', '') for part in name.rstrip('/').split('/')) or p.is_absolute())


def verify_members(path, expected):
    """Return a list of problems; an empty list means the ZIP holds exactly the expected members."""
    problems = []
    try:
        z = zipfile.ZipFile(path)
        infos = z.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, ValueError) as e:
        return [f'not a readable ZIP archive ({type(e).__name__}: {e})']
    names = [i.filename for i in infos]
    dup = [n for n, c in Counter(names).items() if c > 1]
    if dup:
        problems.append(f'duplicate members: {_listed(dup)}')
    folded = Counter(n.rstrip('/').casefold() for n in names)
    clash = [n for n in set(names) if folded[n.rstrip('/').casefold()] > 1 and n not in dup]
    if clash:
        problems.append(f'members differing only in letter case: {_listed(clash)}')
    bad = [n for n in names if unsafe_name(n)]
    if bad:
        problems.append(f'unsafe member paths: {_listed(bad)}')
    enc = [i.filename for i in infos if i.flag_bits & 0x1]
    if enc:
        problems.append(f'encrypted members: {_listed(enc)}')
    links = [i.filename for i in infos if stat.S_ISLNK(i.external_attr >> 16)]
    if links:
        problems.append(f'symbolic links: {_listed(links)}')
    parents = set()
    for p in expected:
        q = PurePosixPath(p).parent
        while str(q) != '.':
            parents.add(str(q) + '/')
            q = q.parent
    unexpected = [n for n in set(names) if n not in expected and not (n.endswith('/') and n in parents)]
    if unexpected:
        problems.append(f'{len(unexpected)} unexpected members: {_listed(unexpected)}')
    missing = [p for p in expected if p not in set(names)]
    if missing:
        problems.append(f'{len(missing)} of {len(expected)} expected members missing: {_listed(missing)}')
    altered = []
    by_name = {}
    for i in infos:
        by_name.setdefault(i.filename, []).append(i)
    for p, h in expected.items():
        for i in by_name.get(p, []):
            try:
                hh = hashlib.sha256()
                with z.open(i) as fh:
                    for b in iter(lambda: fh.read(1 << 20), b''):
                        hh.update(b)
                if hh.hexdigest() != h:
                    altered.append(p)
            except (zipfile.BadZipFile, OSError, EOFError, ValueError, RuntimeError, NotImplementedError):
                altered.append(p + ' (unreadable or CRC error)')
    if altered:
        problems.append(f'{len(altered)} members with the wrong content: {_listed(altered)}')
    return problems


def verify_archive(path, row, expected):
    """Problems with one file judged as the archive described by `row`; [] means verified."""
    path = Path(path)
    if not path.is_file():
        return ['not a regular file']
    problems = []
    if has_container_hash(row):
        if row.get('bytes') and path.stat().st_size != int(row['bytes']):
            problems.append(f'size {path.stat().st_size} differs from the registered {row["bytes"]} bytes')
        h = sha_file(path)
        if h != row['sha256']:
            problems.append(f'SHA-256 {h[:12]}... differs from the registered {row["sha256"][:12]}...')
    if expected is not None:
        problems += verify_members(path, expected)
    if not has_container_hash(row) and expected is None:
        problems.append('neither a container SHA-256 nor a member list is registered, so it cannot be verified')
    return problems


def _may_hold(path, expected):
    """Cheap pre-filter for member-checked archives: does the ZIP list at least one expected path?"""
    try:
        names = set(zipfile.ZipFile(path).namelist())
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, ValueError):
        return False
    return any(p in names for p in list(expected)[:50])


def locate(files, row, expected):
    """Find the registered archive among `files` (any names).

    Returns (verified_path or None, conflicts) where conflicts lists (path, problems) for every
    file that carries the registered name, or plausibly is this archive, but fails verification.
    """
    files = [Path(f) for f in files if Path(f).is_file()]
    conflicts, verified = [], []
    if has_container_hash(row):
        size = int(row['bytes']) if row.get('bytes') else None
        cands = [f for f in files if f.name == row['file'] or size is None or f.stat().st_size == size]
    elif expected is not None:
        cands = [f for f in files if f.name == row['file'] or (f.suffix.lower() == '.zip' and _may_hold(f, expected))]
    else:
        cands = [f for f in files if f.name == row['file']]
    seen = set()
    for f in cands:
        key = f.resolve()
        if key in seen:
            continue
        seen.add(key)
        if has_container_hash(row) and f.name != row['file'] and sha_file(f) != row['sha256']:
            continue  # same size by chance; not a candidate
        problems = verify_archive(f, row, expected)
        if problems:
            if f.name == row['file'] or not has_container_hash(row):
                conflicts.append((f, problems))
        else:
            verified.append(f)
    if not has_container_hash(row) and len({sha_file(f) for f in verified}) > 1:
        conflicts.append((verified[1], ['a second, byte-different archive with the same verified members; record the container SHA-256 to decide']))
    return (verified[0] if verified else None), conflicts
