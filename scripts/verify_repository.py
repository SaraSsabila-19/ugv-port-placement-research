#!/usr/bin/env python3
"""Check repository integrity. Read-only except for the report it writes.

1. Every file listed in PROVENANCE.csv exists with the recorded SHA-256 and size.
2. Every file under archive/ is listed in PROVENANCE.csv (no unlisted additions).
3. Every original SHA256SUMS*.txt manifest inside archive/ is checked. Listed files
   that are present must match. Listed files that are absent are sorted into
   "excluded on purpose" (EXCLUDED_MATERIALS.csv), "omitted from the handover"
   (archive/handover/OMITTED_MEMBERS.csv) or "absent, undocumented". Absent files are
   never counted as passed; only the last group is a failure.

Usage: python scripts/verify_repository.py
Writes: results/verification/repository_integrity.json
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / 'archive'
OWN_FILES = {'archive/packages/ORIGINAL_PACKAGE_SHA256.json'}

# The 8 December 2026 recovery bundle lists its files at bundle paths. Each maps to
# where that file (or a byte-identical copy already present) lives in this repository.
RECOVERY_MANIFEST = 'archive/handover/recovery_20261208/SHA256SUMS.txt'
RECOVERY_MAP = {
    '00_START_HERE.md': 'archive/handover/recovery_20261208/00_START_HERE.md',
    'UGV_W4_Network_Inputs_v1.zip': 'archive/C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip',
    'technical_archive_evidence.zip': 'archive/R18_20_W4_Confirmatory_Candidate_v1/technical_archive_evidence.zip',
    'reference/C2_original_SHA256SUMS.txt': 'archive/C2_reproducibility_v1/SHA256SUMS.txt',
    'reference/W4_original_SHA256SUMS.txt': 'archive/R18_20_W4_Confirmatory_Candidate_v1/SHA256SUMS.txt',
    'reference/R18_13b_VM_20261205T034456_16387.json': 'archive/W4_records/R18_13b_VM_20261205T034456_16387.json',
    'reference/R21_source_audit.json': 'archive/packages/R21_Provenance_Review_v1/evidence/source_audit.json',
}
STARTER = 'UGV_Claude_Starter.zip!/UGV_Claude_Starter/'

# Entries that disagree with an original manifest for reasons recorded in the
# original material itself. They are reported, never counted as matched.
KNOWN_EXCEPTIONS = {
    ('archive/R18_20_W4_Confirmatory_Candidate_v1/SHA256SUMS_R18_18.txt', './README.md'):
        'Inconsistency inside the original deposit: the R18.18 manifest records an earlier README.md, '
        'which R18.20 replaced. The current README.md matches SHA256SUMS.txt and SHA256SUMS_R18_19.txt.',
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    failures = []
    prov = list(csv.DictReader(open(ROOT / 'PROVENANCE.csv', newline='')))
    # GitHub edition: files left out of this edition are listed, with their revision 4
    # SHA-256, in EDITION_EXCLUSIONS.csv. Such a file counts as excluded only if the
    # register's hash equals the provenance hash; it is never counted as verified.
    edition = {}
    if (ROOT / 'EDITION_EXCLUSIONS.csv').is_file():
        edition = {r['path']: r for r in csv.DictReader(open(ROOT / 'EDITION_EXCLUSIONS.csv', newline=''))}
    edition_hashes = {r['sha256'] for r in edition.values()}
    edition_excluded = []
    listed = set()
    for r in prov:
        p = ROOT / r['path']
        listed.add(r['path'])
        if not p.is_file():
            e = edition.get(r['path'])
            if e and e['sha256'] == r['sha256'] and e['bytes'] == r['bytes']:
                edition_excluded.append(r['path'])
            else:
                failures.append(f"missing: {r['path']}")
        elif p.stat().st_size != int(r['bytes']) or sha256(p) != r['sha256']:
            failures.append(f"hash or size mismatch: {r['path']}")
    on_disk = {p.relative_to(ROOT).as_posix() for p in ARCH.rglob('*') if p.is_file()}
    unlisted = sorted(on_disk - listed - OWN_FILES)
    failures += [f'unlisted archive file: {u}' for u in unlisted]

    excluded = [r['original'] for r in csv.DictReader(open(ROOT / 'EXCLUDED_MATERIALS.csv', newline=''))]
    excluded_hashes = {r['sha256'] for r in csv.DictReader(open(ROOT / 'EXCLUDED_MATERIALS.csv', newline=''))}
    omitted = [r for r in csv.DictReader(open(ARCH / 'handover/OMITTED_MEMBERS.csv', newline=''))]
    omitted_names = [next((v for k, v in r.items() if k and 'member' in k.lower()), '') for r in omitted]
    omitted_hashes = {v for r in omitted for k, v in r.items() if k and 'sha' in k.lower()}

    by_origin = {r['origin'][len(STARTER):]: r['path'] for r in prov if r['origin'].startswith(STARTER)}
    pkg_containers = json.loads((ARCH / 'packages/ORIGINAL_PACKAGE_SHA256.json').read_text())

    manifests = []
    for m in sorted(ARCH.rglob('SHA256SUMS*.txt')):
        base = m.parent
        mrel = m.relative_to(ROOT).as_posix()
        handover = mrel == 'archive/handover/SHA256SUMS.txt'
        res = dict(manifest=mrel, entries=0, matched=0, matched_in_parent_folder=0,
                   matched_in_repository_location=0, package_container_hash_recorded=[],
                   known_exceptions=[], mismatched=[],
                   absent_excluded=[], absent_omitted=[], absent_undocumented=[])
        for line in m.read_text().splitlines():
            if not line.strip():
                continue
            digest, name = line.split(None, 1)
            name = name.lstrip('*').strip()
            res['entries'] += 1
            p = base / name
            if (mrel, name) in KNOWN_EXCEPTIONS:
                res['known_exceptions'].append(dict(file=name, reason=KNOWN_EXCEPTIONS[mrel, name]))
                continue
            if mrel == RECOVERY_MANIFEST:
                clean = name[2:] if name.startswith('./') else name
                if clean in RECOVERY_MAP:
                    if sha256(ROOT / RECOVERY_MAP[clean]) == digest:
                        res['matched_in_repository_location'] += 1
                    else:
                        res['mismatched'].append(name)
                    continue
                if pkg_containers.get(clean) == digest:
                    res['package_container_hash_recorded'].append(clean)
                    continue
            if mrel.startswith('archive/handover/recovery_') and mrel != RECOVERY_MANIFEST:
                clean = name[2:] if name.startswith('./') else name
                if (ARCH / clean).is_file():
                    if sha256(ARCH / clean) == digest:
                        res['matched_in_repository_location'] += 1
                    else:
                        res['mismatched'].append(name)
                    continue
            if handover:
                clean = name[2:] if name.startswith('./') else name
                if clean in by_origin:
                    if sha256(ROOT / by_origin[clean]) == digest:
                        res['matched_in_repository_location'] += 1
                    else:
                        res['mismatched'].append(name)
                    continue
                if clean.startswith('original_packages/') and pkg_containers.get(clean.split('/')[-1]) == digest:
                    res['package_container_hash_recorded'].append(clean)
                    continue
            if not p.is_file() and base.name == 'supporting_records' and (base.parent / name).is_file():
                if sha256(base.parent / name) == digest:
                    res['matched_in_parent_folder'] += 1
                else:
                    res['mismatched'].append(name)
                continue
            if p.is_file():
                if sha256(p) == digest:
                    res['matched'] += 1
                else:
                    res['mismatched'].append(name)
            elif digest in edition_hashes:
                res.setdefault('absent_excluded_from_edition', []).append(name)
            elif digest in excluded_hashes or any(e.endswith('/' + name) for e in excluded):
                res['absent_excluded'].append(name)
            elif digest in omitted_hashes or any(o and (o.endswith('/' + name) or o == name) for o in omitted_names):
                res['absent_omitted'].append(name)
            else:
                res['absent_undocumented'].append(name)
        if res['mismatched']:
            failures.append(f"{res['manifest']}: {len(res['mismatched'])} mismatched")
        if res['absent_undocumented']:
            failures.append(f"{res['manifest']}: absent and undocumented: {res['absent_undocumented']}")
        manifests.append(res)

    # Network inputs: are the figure-source graphs the exact runtime graphs?
    inputs = []
    prof = json.loads((ARCH / 'R18_20_W4_Confirmatory_Candidate_v1/preflight/baseline/profiles/nominal__A.json').read_text())
    for label, path, expected in [
            ('UM runtime graph (W4 profile hash)', 'archive/R23_Publication_Assets_v1/sources/UM.graphml', prof['graph']['sha256']),
            ('UTP runtime graph (W2 nominal input)', 'archive/R23_Publication_Assets_v1/sources/UTP.graphml',
             sha256(ARCH / 'C2_reproducibility_v1/campaigns/W2/nominal/utp_graph.graphml'))]:
        got = sha256(ROOT / path)
        inputs.append(dict(check=label, file=path, expected=expected, observed=got, match=got == expected))
        if got != expected:
            failures.append(f'input identity: {label}')
    import zipfile
    um_zip = ARCH / 'C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip'
    with zipfile.ZipFile(um_zip) as z:
        for key in ['graph', 'registry']:
            spec = prof[key]
            member = 'w4_network_input_staging_v1/' + spec['path']
            got = hashlib.sha256(z.read(member)).hexdigest()
            label = f'UM {key} inside UGV_W4_Network_Inputs_v1.zip (W4 profile hash)'
            inputs.append(dict(check=label, file=f'{um_zip.relative_to(ROOT).as_posix()}!/{member}',
                               expected=spec['sha256'], observed=got, match=got == spec['sha256']))
            if got != spec['sha256']:
                failures.append(f'input identity: {label}')

    unknown = sorted(set(edition) - {r['path'] for r in prov})
    failures += [f'edition exclusion not in PROVENANCE.csv: {u}' for u in unknown]
    report = dict(
        edition=dict(exclusions_registered=len(edition), provenance_rows_excluded=len(edition_excluded),
                     excluded_paths=edition_excluded),
        network_input_identity=inputs,
        provenance_entries=len(prov),
        provenance_status_counts={s: sum(r['status'] == s for r in prov) for s in sorted({r['status'] for r in prov})},
        archive_files_on_disk=len(on_disk),
        unlisted_files=unlisted,
        original_manifests=manifests,
        manifest_totals=dict(
            entries=sum(x['entries'] for x in manifests),
            matched=sum(x['matched'] + x['matched_in_parent_folder'] + x['matched_in_repository_location'] for x in manifests),
            package_containers_extracted=sum(len(x['package_container_hash_recorded']) for x in manifests),
            known_exceptions=sum(len(x['known_exceptions']) for x in manifests),
            absent_excluded=sum(len(x['absent_excluded']) for x in manifests),
            absent_excluded_from_edition=sum(len(x.get('absent_excluded_from_edition', [])) for x in manifests),
            absent_omitted=sum(len(x['absent_omitted']) for x in manifests),
            absent_undocumented=sum(len(x['absent_undocumented']) for x in manifests),
            mismatched=sum(len(x['mismatched']) for x in manifests)),
        failures=failures,
        passed=not failures,
        note=('Files that an original manifest lists but that are absent here were excluded on purpose '
              '(manuscript material) or were never handed over. They are listed, not verified.'),
    )
    out = ROOT / 'results/verification'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'repository_integrity.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ['edition', 'provenance_entries', 'provenance_status_counts',
                                             'archive_files_on_disk', 'manifest_totals', 'passed']}, indent=2))
    for f in failures:
        print('FAIL', f)
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())
