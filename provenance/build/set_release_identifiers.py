#!/usr/bin/env python3
"""Record the release's Zenodo DOI and the W9 archive checksums in the release sources.

  --doi 10.5281/zenodo.N        the DOI reserved for the deposit (Zenodo: "Get a DOI now!")
  --w9-record FILE              W9_ASSEMBLY_RECORD.json written by assemble_w9_archives.py

Edits, in the source tree given by --tree: README.md, CITATION.cff, docs/external_data.md and
provenance/EXTERNAL_FILES.csv (download URL https://zenodo.org/records/N/files/<file>?download=1
for every archive deposited in this record; container SHA-256 and size of both W9 archives).
Nothing else changes. Rebuild the release afterwards (assemble_final_repository.py, then
finalize_release.py) so that FILE_PROVENANCE.csv and SHA256SUMS.txt follow.
verify_all.py checks that the DOI is the same everywhere and that every URL points into its record.

Usage: python -I set_release_identifiers.py --tree DIR [--doi DOI] [--w9-record FILE]
"""
import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

DEPOSITED = {'W5_FINAL_MECHANISM_EVIDENCE.zip', 'W5A_COMPLETE_PILOT_144.zip', 'W10_FULL_EVIDENCE.tar.gz',
             'R18_19_W4_Pilot_Candidate_v1_REVIEW.zip', 'R18_20_W4_Confirmatory_Candidate_v1_REVIEW.zip',
             'R18_20_AUDIT_20261205T175152_4744.json', 'W9_STEP06_EXPORT.zip', 'W9_v0.3_FROZEN_RELEASE_REMAINDER.zip'}
README_OLD = 'The large archives listed in `docs/external_data.md` will be deposited on Zenodo; the record\'s DOI is added at release.'
DOCS_OLD = 'The archives are to be deposited on Zenodo. Once the record is public, its DOI and file URLs are entered in `provenance/EXTERNAL_FILES.csv` and the files can be downloaded and checked with:'


def replace_once(path, old, new):
    t = path.read_text(encoding='utf-8')
    if t.count(old) != 1:
        sys.exit(f'{path}: expected the placeholder text exactly once; was the DOI already set?')
    path.write_text(t.replace(old, new), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tree', required=True)
    ap.add_argument('--doi')
    ap.add_argument('--w9-record')
    a = ap.parse_args()
    tree = Path(a.tree)
    regp = tree / 'provenance/EXTERNAL_FILES.csv'
    rows = list(csv.DictReader(open(regp, newline='', encoding='utf-8')))
    fields = list(rows[0])
    if a.doi:
        m = re.fullmatch(r'10\.5281/zenodo\.(\d+)', a.doi)
        if not m:
            sys.exit('the DOI must have the form 10.5281/zenodo.<record number>')
        rec = m.group(1)
        url = f'https://doi.org/{a.doi}'
        replace_once(tree / 'README.md', README_OLD,
                     f'The large archives listed in `docs/external_data.md` are deposited on Zenodo: {url} (DOI {a.doi}).')
        replace_once(tree / 'docs/external_data.md', DOCS_OLD,
                     f'The archives are deposited on Zenodo under {url} (DOI {a.doi}). Download and check them with:')
        cff = tree / 'CITATION.cff'
        t = cff.read_text(encoding='utf-8')
        if 'doi:' in t:
            sys.exit('CITATION.cff already has a DOI')
        t = t.replace('version: 1.0.0\n', f'version: 1.0.0\ndoi: {a.doi}\n', 1)
        t = t.replace('repository-code:', f'identifiers:\n  - type: doi\n    value: {a.doi}\n    description: "Zenodo deposit of release 1.0.0 and its external archives"\nrepository-code:', 1)
        cff.write_text(t, encoding='utf-8')
        for r in rows:
            if r['host'] == 'Zenodo':
                if r['file'] not in DEPOSITED:
                    sys.exit(f'unexpected deposited archive {r["file"]}')
                r['url'] = f'https://zenodo.org/records/{rec}/files/{r["file"]}?download=1'
                r['status'] = f'deposited, DOI {a.doi}'
    if a.w9_record:
        archives = json.loads(Path(a.w9_record).read_text())['archives']
        for r in rows:
            if r['file'] in archives:
                x = archives[r['file']]
                if not re.fullmatch(r'[0-9a-f]{64}', x['sha256']):
                    sys.exit(f'bad SHA-256 for {r["file"]}')
                r['sha256'], r['bytes'] = x['sha256'], str(x['bytes'])
                r['content'] = re.sub(r'; container hash not recorded, every receipt hash is$', '', r['content'])
    b = io.StringIO()
    w = csv.DictWriter(b, fields, lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    regp.write_text(b.getvalue(), encoding='utf-8')
    print('updated', tree)


if __name__ == '__main__':
    sys.exit(main())
