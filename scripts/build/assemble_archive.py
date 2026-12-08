#!/usr/bin/env python3
"""Build the archive/ layer, PROVENANCE.csv and EXCLUDED_MATERIALS.csv of this repository.

This is the tool that assembled the repository. It is kept so the assembly can be
audited and repeated. It is not part of scripts/run_all.py and is not needed to
verify anything.

Inputs (paths given on the command line):
  --starter   extracted UGV_Claude_Starter.zip (folder UGV_Claude_Starter/)
  --packages  folder holding the seven original_packages/*_REVIEW.zip files, each
              extracted into a folder named after the zip without _REVIEW.zip
  --restore   folder holding files from earlier deliveries used to restore omitted
              members: W1/, W2/, W3/receipts.zip from
              CLAUDE_W1_W2_W3_HANDOVER_20261126_084700.zip; the Stress mechanism zip
              at its path inside UGV_Mechanism_Integrated_20261121.zip; and
              receipts/*.json from UGV_Stress_Factorial_Results_20261121.zip
  --recovered folder holding the 8 December 2026 recovery deliveries, unpacked:
              UGV_Repository_Missing_Evidence.zip (its top-level files and
              reference/), with UGV_Repository_Missing_Evidence.zip itself and
              Stress_original_receipts.zip placed alongside
  --recovered2 folder holding the second recovery delivery of 8 December 2026 under
              original names: the three C2 supporting archives, the R18.13b review
              ZIP, UGV_R23_Missing_PNG_Figures.zip, its SHA256SUMS.txt, and the seven
              PNGs at R23_Publication_Assets_v1/figures/
  --recovered3 folder holding C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip (delivered
              8 December 2026)
  --out       repository root to write

Every restored file is accepted only if its SHA-256 equals the value recorded in
the starter's OMITTED_MEMBERS.csv (or, for Stress receipts, in the frozen
completion receipt). The script stops on any mismatch.
"""
import argparse, csv, hashlib, json, os, shutil, sys, zipfile
from pathlib import Path

_ap = argparse.ArgumentParser()
_ap.add_argument('--starter', required=True)
_ap.add_argument('--packages', required=True)
_ap.add_argument('--restore', required=True)
_ap.add_argument('--recovered', required=True)
_ap.add_argument('--recovered2', required=True)
_ap.add_argument('--recovered3', required=True)
_ap.add_argument('--out', required=True)
_args = _ap.parse_args()
IN = Path(_args.starter)
PK = Path(_args.packages)
RS = Path(_args.restore)
RC = Path(_args.recovered)
RC2 = Path(_args.recovered2)
RC3 = Path(_args.recovered3)
OUT = Path(_args.out)
A = OUT / 'archive'

EXCLUDE_NAMES = {
    'manuscript.tex', 'manuscript.pdf', 'supplement.tex', 'supplement.pdf',
    'METHODS_DRAFT.md', 'RESULTS_INSERTIONS.md', 'RELATED_WORK_DRAFT.md',
    'MANUSCRIPT_TABLES.md', 'FIGURE_CAPTIONS.md', 'ISSUE_REGISTER.md',
    'R25_independent_review.md', 'R25_internal_review.md', 'R25_revision_insertions.md',
    'R22_update_review.md', 'Claude_R22_scientific_review.md',
    'REVIEW_NOTES.md', 'REVISION_REGISTER.md', 'FULL_REVIEW_CROSSWALK.md',
    'FINAL_FOLLOWUP.md', 'SCIENTIFIC_CLOSURE.md', 'AUTHOR_ACTIONS.md',
    'R22A_UM_Regime_Reconciliation_v1_MANUSCRIPT_NOTES.md',
    'REVIEW_DECISIONS.md',
}
EXCLUDE_RELPATHS = {
    'R22C_Methodology_Corrections_v1_FIX2/supplement/C4_revised.md',
    'R22C_Methodology_Corrections_v1_FIX2/supplement/M5_revised.md',
    'R25B_Final_Followup_v1/README.md',
}
REASON = {
    'manuscript.tex': 'manuscript source', 'manuscript.pdf': 'manuscript PDF',
    'supplement.tex': 'manuscript supplement source', 'supplement.pdf': 'manuscript supplement PDF',
}

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

def excluded(rel):
    name = rel.split('/')[-1]
    return name in EXCLUDE_NAMES or rel in EXCLUDE_RELPATHS

prov, excl = [], []

def add(src, dst_rel, origin, status):
    dst = OUT / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    prov.append(dict(path=dst_rel, sha256=sha(dst), bytes=dst.stat().st_size, origin=origin, status=status))

def copy_tree(src_root, dst_prefix, origin_prefix, status='original'):
    for p in sorted(src_root.rglob('*')):
        if p.is_file():
            rel = p.relative_to(src_root).as_posix()
            full_rel = f'{src_root.name}/{rel}'
            if excluded(full_rel):
                excl.append(dict(original=(f'{origin_prefix}/{full_rel}' if origin_prefix.endswith('selected_original_files') else f'{origin_prefix}!/{full_rel}'), sha256=sha(p), bytes=p.stat().st_size,
                                 reason=REASON.get(p.name, 'manuscript text, manuscript draft or manuscript-review correspondence')))
                continue
            add(p, f'{dst_prefix}/{full_rel}', (f'{origin_prefix}/{full_rel}' if origin_prefix.endswith('selected_original_files') else f'{origin_prefix}!/{full_rel}'), status)

OUT.mkdir(parents=True, exist_ok=True)
for _d in ['archive']:
    if (OUT / _d).exists():
        shutil.rmtree(OUT / _d)

# 1. Starter handover records
for n in ['00_START_HERE.md', 'SOURCE_MAP.csv', 'OMITTED_MEMBERS.csv', 'SHA256SUMS.txt', 'verify_starter.py']:
    add(IN / n, f'archive/handover/{n}', f'UGV_Claude_Starter.zip!/UGV_Claude_Starter/{n}', 'original')

# 2. Selected original files (C2, W4 candidate, R23)
sel = IN / 'selected_original_files'
for d in ['C2_reproducibility_v1', 'R18_20_W4_Confirmatory_Candidate_v1', 'R23_Publication_Assets_v1']:
    copy_tree(sel / d, 'archive', 'UGV_Claude_Starter.zip!/UGV_Claude_Starter/selected_original_files')

# 3. Restored omitted members
H = 'CLAUDE_W1_W2_W3_HANDOVER_20261126_084700.zip'
M = 'UGV_Mechanism_Integrated_20261121.zip'
MM = 'UGV_Mechanism_Integrated_20261121/manuscript/supplement/stress_archive_mechanism/UGV_Stress_Archive_Mechanism_Results_v1.zip'
restore = {
    'C2_reproducibility_v1/campaigns/W1/receipts.zip': (RS / 'W1/receipts.zip', f'{H}!/W1/receipts.zip'),
    'C2_reproducibility_v1/campaigns/W2/receipts.zip': (RS / 'W2/receipts.zip', f'{H}!/W2/receipts.zip'),
    'C2_reproducibility_v1/campaigns/W3/receipts.zip': (RS / 'W3/receipts.zip', f'{H}!/W3/receipts.zip'),
    'C2_reproducibility_v1/supporting/UGV_Stress_Archive_Mechanism_Results_v1.zip': (RS / MM, f'{M}!/{MM}'),
}
omitted = {r['member']: r['sha256'] for r in csv.DictReader(open(IN / 'OMITTED_MEMBERS.csv'))}
for rel, (src, came_from) in restore.items():
    want = omitted[rel]
    if sha(src) != want:
        sys.exit(f'restore hash mismatch {rel}')
    add(src, f'archive/{rel}', f'byte-identical to C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip!/{rel} (SHA-256 in OMITTED_MEMBERS.csv); copy taken from {came_from}', 'restored_byte_identical')

# Recovered originals (delivered 8 December 2026). Each must match the hash recorded
# in the starter's OMITTED_MEMBERS.csv, which is also the hash in the original C2 or
# R18_20 manifest.
BUNDLE = 'UGV_Repository_Missing_Evidence.zip'
recovered = {
    'C2_reproducibility_v1/campaigns/Stress/receipts.zip':
        (RC / 'Stress_original_receipts.zip', 'Stress_original_receipts.zip (recovery delivery, 8 December 2026)'),
    'C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip':
        (RC / 'UGV_W4_Network_Inputs_v1.zip', f'{BUNDLE}!/UGV_W4_Network_Inputs_v1.zip (recovery delivery, 8 December 2026)'),
    'R18_20_W4_Confirmatory_Candidate_v1/technical_archive_evidence.zip':
        (RC / 'technical_archive_evidence.zip', f'{BUNDLE}!/technical_archive_evidence.zip (recovery delivery, 8 December 2026)'),
}
for rel, (src, came_from) in recovered.items():
    if sha(src) != omitted[rel]:
        sys.exit(f'recovered hash mismatch {rel}')
    add(src, f'archive/{rel}', f'byte-identical to the original member {rel} (SHA-256 in OMITTED_MEMBERS.csv and the original manifest); copy taken from {came_from}', 'restored_byte_identical')

# R18.13b VM report: its SHA-256 is recorded in preflight/R18_13b_independent_audit.json
vm = 'R18_13b_VM_20261205T034456_16387.json'
aud = json.load(open(sel / 'R18_20_W4_Confirmatory_Candidate_v1/preflight/R18_13b_independent_audit.json'))
if sha(RC / 'reference' / vm) != aud['report_sha256']:
    sys.exit('R18.13b VM report hash mismatch')
add(RC / 'reference' / vm, f'archive/W4_records/{vm}', f'{BUNDLE}!/reference/{vm} (recovery delivery, 8 December 2026); SHA-256 recorded in R18_20 preflight/R18_13b_independent_audit.json', 'restored_byte_identical')

# Second recovery delivery (8 December 2026)
D2 = 'second recovery delivery, 8 December 2026'
for n in ['C1_W2_Posthoc_Reproducibility_v1_REVIEW.zip', 'UGV_Development_Records_20261120.zip',
          'UGV_Archive_Mechanism_Results_v1.zip']:
    rel = f'C2_reproducibility_v1/supporting/{n}'
    if sha(RC2 / n) != omitted[rel]:
        sys.exit(f'recovered hash mismatch {rel}')
    add(RC2 / n, f'archive/{rel}', f'byte-identical to the original member {rel} (SHA-256 in OMITTED_MEMBERS.csv and the original C2 manifest); copy taken from {n} ({D2})', 'restored_byte_identical')
for p in sorted((RC2 / 'R23_Publication_Assets_v1/figures').glob('*.png')):
    rel = f'R23_Publication_Assets_v1/figures/{p.name}'
    if sha(p) != omitted[rel]:
        sys.exit(f'recovered hash mismatch {rel}')
    add(p, f'archive/{rel}', f'byte-identical to the original member {rel} (SHA-256 in OMITTED_MEMBERS.csv and the original R23 manifest); copy taken from UGV_R23_Missing_PNG_Figures.zip!/{rel} ({D2})', 'restored_byte_identical')
# The R18.13b review ZIP has no container hash in any earlier record. All of its 68 files are
# byte-identical to archive/R18_20_W4_Confirmatory_Candidate_v1/technical/, and its
# evidence/live_R18_13a.json matches the staging report hash in the R18.13b VM report.
# It is kept as a container because preflight/audit_completed.py takes it as --review.
r13 = 'R18_13b_Completed_Technical_Archives_v1_REVIEW.zip'
with zipfile.ZipFile(RC2 / r13) as z:
    for n in z.namelist():
        if n.endswith('/'):
            continue
        tail = n.split('/', 1)[1]
        twin = sel / 'R18_20_W4_Confirmatory_Candidate_v1/technical' / tail
        if not twin.is_file() or hashlib.sha256(z.read(n)).hexdigest() != sha(twin):
            sys.exit(f'R18.13b review member differs from archived technical copy: {n}')
add(RC2 / r13, f'archive/W4_records/{r13}', f'{r13} ({D2}); no earlier container hash; every member byte-identical to R18_20 technical/', 'original_container_members_verified')
for n in ['SHA256SUMS.txt']:
    add(RC2 / n, f'archive/handover/recovery_20261208b/{n}', f'UGV_R23_Missing_PNG_Figures.zip!/{n}', 'original')

# Original C2 deposit container. Its SHA-256 is recorded in R22D reproduce.py. Every member
# must be byte-identical to the extracted archive/C2_reproducibility_v1/ copy, and vice versa.
c2 = 'C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip'
if sha(RC3 / c2) != 'dca689ca8f5c5c95be6455f06519adc8563b944d68fd2e4ca684f71dbdab2223':
    sys.exit('C2 deposit hash mismatch')
with zipfile.ZipFile(RC3 / c2) as z:
    mem = [n for n in z.namelist() if not n.endswith('/')]
    for n in mem:
        if hashlib.sha256(z.read(n)).hexdigest() != sha(A / n):
            sys.exit('C2 deposit member differs from archive: ' + n)
    have = {p.relative_to(A).as_posix() for p in (A / 'C2_reproducibility_v1').rglob('*') if p.is_file()}
    if have != set(mem):
        sys.exit('C2 deposit and archived C2 folder hold different file sets')
add(RC3 / c2, f'archive/containers/{c2}', f'{c2} (delivered 8 December 2026); SHA-256 recorded in R22D reproduce.py; all 204 members byte-identical to archive/C2_reproducibility_v1/', 'original_container_hash_recorded')

# The recovery bundle's own records
for n in ['00_START_HERE.md', 'SHA256SUMS.txt']:
    add(RC / n, f'archive/handover/recovery_20261208/{n}', f'{BUNDLE}!/{n}', 'original')

# 4. W4 frozen records supplied loose
for n in ['R18_19_W4_Pilot_APPROVAL.json', 'R18_20_W4_Confirmatory_APPROVAL.json', 'R18_20_CONFIRM_RELEASE.json',
          'R18_20_ANALYSIS_20261206T195113_4744.json', 'R20_VM_AUDIT_20261207T050823_4834.json']:
    add(IN / 'original_packages' / n, f'archive/W4_records/{n}', f'UGV_Claude_Starter.zip!/UGV_Claude_Starter/original_packages/{n}', 'original')
excl.append(dict(original='UGV_Claude_Starter.zip!/UGV_Claude_Starter/original_packages/R25_independent_review.md',
                 sha256=sha(IN / 'original_packages/R25_independent_review.md'),
                 bytes=(IN / 'original_packages/R25_independent_review.md').stat().st_size,
                 reason='manuscript-review correspondence'))

# 5. Review packages, extracted with manuscript material removed
pkg_hash = {}
for z in sorted((IN / 'original_packages').glob('*.zip')):
    pkg_hash[z.name] = sha(z)
for d in sorted(PK.iterdir()):
    zipname = d.name + '_REVIEW.zip'
    copy_tree(d, 'archive/packages', f'{zipname} (sha256 {pkg_hash[zipname]})')

r22zip = RC / 'R22_UM_Regime_Audit_v1_REVIEW.zip'
bundle_sums = {l.split()[1].lstrip('*'): l.split()[0] for l in (RC / 'SHA256SUMS.txt').read_text().splitlines() if l.strip()}
if sha(r22zip) != bundle_sums['R22_UM_Regime_Audit_v1_REVIEW.zip']:
    sys.exit('R22 audit package hash mismatch')
pkg_hash[r22zip.name] = sha(r22zip)
_tmp = OUT.parent / '_r22_extract'
if _tmp.exists():
    shutil.rmtree(_tmp)
with zipfile.ZipFile(r22zip) as z:
    z.extractall(_tmp)
copy_tree(_tmp / 'R22_UM_Regime_Audit_v1', 'archive/packages', f'{BUNDLE}!/{r22zip.name} (sha256 {pkg_hash[r22zip.name]})')
shutil.rmtree(_tmp)

with open(OUT / 'PROVENANCE.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['path', 'sha256', 'bytes', 'status', 'origin'])
    w.writeheader(); w.writerows(sorted(prov, key=lambda r: r['path']))
with open(OUT / 'EXCLUDED_MATERIALS.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['original', 'sha256', 'bytes', 'reason'])
    w.writeheader(); w.writerows(sorted(excl, key=lambda r: r['original']))
json.dump(pkg_hash, open(OUT / 'archive/packages/ORIGINAL_PACKAGE_SHA256.json', 'w'), indent=2)
print(len(prov), 'files archived;', len(excl), 'excluded')
