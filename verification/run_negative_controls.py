#!/usr/bin/env python3
"""Negative controls: verify_all.py must fail on damaged copies of the repository, and the
external-archive checks must reject missing, corrupted, incomplete and wrongly named archives.

Each test copies the repository (without .git) to a temporary folder, damages the copy in one
way, and runs verify_all.py on it. Half of the tests also update SHA256SUMS.txt and
FILE_PROVENANCE.csv to match the damage, as a careful forger would, so that the recomputation
itself, not only the hash check, has to catch the change. The repository is never modified.

The external-archive controls build small synthetic archives in a temporary folder and pass
them through the same code that verify_all.py and fetch_external_data.py use; three more run
verify_all.py --external against the real manifests with damaged stand-ins. With --external DIR
(a folder holding the two W5 archives) four controls on damaged copies of the real archives run too.

Usage: python verification/run_negative_controls.py [--external DIR]   (about 2 minutes)
"""
import argparse
import csv
import hashlib
import io
import os
import warnings
import zipfile
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'verification'))
import external_archives as xa  # noqa: E402
RESULTS = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def copy(tmp, name):
    d = Path(tmp) / name
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns('.git', '__pycache__', 'external_data'))
    return d


def forge(repo, rel):
    """Make SHA256SUMS.txt and FILE_PROVENANCE.csv agree with a changed file."""
    h, n = sha(repo / rel), (repo / rel).stat().st_size
    lines = [(f'{h}  {rel}' if l.split(None, 1)[1] == rel else l) for l in (repo / 'SHA256SUMS.txt').read_text().splitlines()]
    pr = list(csv.DictReader(open(repo / 'provenance/FILE_PROVENANCE.csv', newline='')))
    for r in pr:
        if r['path'] == rel:
            r['sha256'], r['bytes'] = h, n
    with open(repo / 'provenance/FILE_PROVENANCE.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(pr[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(pr)
    ph = sha(repo / 'provenance/FILE_PROVENANCE.csv')
    lines = [(f'{ph}  provenance/FILE_PROVENANCE.csv' if l.split(None, 1)[1] == 'provenance/FILE_PROVENANCE.csv' else l) for l in lines]
    (repo / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n')


def run(repo, *sections):
    a = [sys.executable, '-B', str(repo / 'verification/verify_all.py')] + (['--only', *sections] if sections else [])
    p = subprocess.run(a, cwd=repo, capture_output=True, text=True)
    fails = [l for l in p.stdout.splitlines() if l.startswith('FAIL')]
    return p.returncode, fails


def test(name, expect_pass, rc, fails):
    ok = (rc == 0) == expect_pass
    RESULTS.append(dict(test=name, expected='pass' if expect_pass else 'fail', observed='pass' if rc == 0 else 'fail', ok=ok,
                        caught_by=fails[:2]))
    print(f"{'ok  ' if ok else 'FAIL'} {name}: expected {'pass' if expect_pass else 'fail'}" + (f' | {fails[0][:110]}' if fails else ''))


def edit_json(p, fn):
    d = json.loads(p.read_text())
    fn(d)
    p.write_text(json.dumps(d))


# ---- external-archive controls -------------------------------------------------------------

SYN_MEMBERS = {f'CONF-{s}/receipts/SYN-{s}-{i:03d}.json': f'{{"job_id": "SYN-{s}-{i:03d}", "unserved": {i}}}\n'.encode()
               for s in 'AC' for i in range(15)}
SYN_TIME = (2026, 12, 18, 0, 0, 0)
SYN_LISTED = {'pilot/' + k: v for k, v in SYN_MEMBERS.items()}
W9S_STEP06 = {f'CONF-{s}/receipts/W9S-{s}-{i:02d}.json': f'{{"job": "W9S-{s}-{i:02d}"}}\n'.encode() for s in 'AC' for i in range(4)}
W9S_RELEASE = {'CHANGE_REGISTER.md': b'# changes\n', 'outputs/OFFLINE_TESTS.txt': b'ok\n', 'tests/test_x.py': b'assert True\n'}


def build_zip(path, members, time=SYN_TIME, dup=None):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_STORED) as z:
            for n in sorted(members):
                z.writestr(zipfile.ZipInfo(n, date_time=time), members[n])
            if dup:
                z.writestr(zipfile.ZipInfo(dup[0], date_time=time), dup[1])
    return path


def fake_root(tmp):
    """A minimal tree with a synthetic register, coverage file and the real verification scripts."""
    fr = Path(tmp) / 'fake_root'
    (fr / 'provenance/original_manifests').mkdir(parents=True)
    (fr / 'verification').mkdir()
    (fr / 'provenance/build').mkdir()
    for f in ('external_archives.py', 'fetch_external_data.py'):
        shutil.copy(ROOT / 'verification' / f, fr / 'verification' / f)
    shutil.copy(ROOT / 'provenance/build/assemble_w9_archives.py', fr / 'provenance/build/assemble_w9_archives.py')
    cov = [dict(manifest='syn', member=n, sha256=hashlib.sha256(b).hexdigest(), status='held_externally', location=loc)
           for loc, mm in (('SYN_MEMBERS.zip', SYN_MEMBERS), ('W9_STEP06_EXPORT.zip', W9S_STEP06), ('W9_v0.3_FROZEN_RELEASE_REMAINDER.zip', W9S_RELEASE))
           for n, b in mm.items()]
    with open(fr / 'provenance/ORIGINAL_MANIFEST_COVERAGE.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, ['manifest', 'member', 'sha256', 'status', 'location'], lineterminator='\n'); w.writeheader(); w.writerows(cov)
    with open(fr / 'provenance/original_manifests/SYN_LIST.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, ['member', 'bytes', 'sha256'], lineterminator='\n'); w.writeheader()
        w.writerows(dict(member=n, bytes=len(b), sha256=hashlib.sha256(b).hexdigest()) for n, b in SYN_LISTED.items())
    hashed = build_zip(Path(tmp) / 'SYN_HASHED.zip', SYN_LISTED)
    blob = Path(tmp) / 'SYN_BLOB.bin'
    blob.write_bytes(os.urandom(4096))
    reg = [dict(file='SYN_MEMBERS.zip', sha256='', bytes='', required='yes', members='coverage:SYN_MEMBERS.zip', url=''),
           dict(file='SYN_HASHED.zip', sha256=xa.sha_file(hashed), bytes=hashed.stat().st_size, required='yes',
                members='list:provenance/original_manifests/SYN_LIST.csv', url=''),
           dict(file='SYN_BLOB.bin', sha256=xa.sha_file(blob), bytes=blob.stat().st_size, required='yes', members='', url=''),
           dict(file='W9_STEP06_EXPORT.zip', sha256='', bytes='', required='no', members='coverage:W9_STEP06_EXPORT.zip', url=''),
           dict(file='W9_v0.3_FROZEN_RELEASE_REMAINDER.zip', sha256='', bytes='', required='no', members='coverage:W9_v0.3_FROZEN_RELEASE_REMAINDER.zip', url='')]
    with open(fr / 'provenance/EXTERNAL_FILES.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, ['file', 'sha256', 'bytes', 'required', 'members', 'url'], lineterminator='\n'); w.writeheader(); w.writerows(reg)
    return fr, {r['file']: r for r in xa.load_register(fr)}, hashed, blob


def judge(fr, reg, name, folder):
    """The decision verify_all.py makes: verified copy found and no conflicting copy."""
    hit, conflicts = xa.locate([p for p in Path(folder).rglob('*') if p.is_file()], reg[name], xa.expected_members(fr, reg[name]))
    detail = [f'{f.name}: {pr[0]}' for f, pr in conflicts] or ([] if hit else ['not found'])
    return (0 if hit and not conflicts else 1), ['FAIL ' + d for d in detail]


def case_dir(tmp, label, files):
    d = Path(tmp) / 'cases' / label
    d.mkdir(parents=True)
    for name, data in files.items():
        (d / name).write_bytes(data)
    return d


def flip(b, at):
    b = bytearray(b); b[at] ^= 0x01
    return bytes(b)


def external_controls(tmp):
    fr, reg, hashed, blob = fake_root(tmp)
    good = build_zip(Path(tmp) / 'good.zip', SYN_MEMBERS).read_bytes()
    first = sorted(SYN_MEMBERS)[0]
    zb = lambda m, **k: build_zip(Path(tmp) / 'tmp.zip', m, **k).read_bytes()
    t = lambda name, expect, folder, archive='SYN_MEMBERS.zip': test(name, expect, *judge(fr, reg, archive, folder))
    t('W9-type archive with all members correct is accepted', True, case_dir(tmp, 'm1', {'SYN_MEMBERS.zip': good}))
    t('correct archive under another file name is found by content', True, case_dir(tmp, 'm2', {'copy (1).zip': good}))
    t('one member missing', False, case_dir(tmp, 'm3', {'SYN_MEMBERS.zip': zb({k: v for k, v in SYN_MEMBERS.items() if k != first})}))
    t('one member altered', False, case_dir(tmp, 'm4', {'SYN_MEMBERS.zip': zb({**SYN_MEMBERS, first: b'{"tampered": true}\n'})}))
    t('one unexpected member added', False, case_dir(tmp, 'm5', {'SYN_MEMBERS.zip': zb({**SYN_MEMBERS, 'CONF-A/receipts/EXTRA.json': b'{}'})}))
    t('conflicting duplicate member', False, case_dir(tmp, 'm6', {'SYN_MEMBERS.zip': zb(SYN_MEMBERS, dup=(first, b'{"other": 1}\n'))}))
    renamed = {('CONF-A/receipts/RENAMED.json' if k == first else k): v for k, v in SYN_MEMBERS.items()}
    t('one member stored under another path', False, case_dir(tmp, 'm7', {'SYN_MEMBERS.zip': zb(renamed)}))
    t('member with an unsafe path (../)', False, case_dir(tmp, 'm8', {'SYN_MEMBERS.zip': zb({**SYN_MEMBERS, '../escape.json': b'{}'})}))
    i = good.index(SYN_MEMBERS[first])
    t('archive corrupted inside a member (CRC error)', False, case_dir(tmp, 'm9', {'SYN_MEMBERS.zip': flip(good, i + 3)}))
    t('truncated archive', False, case_dir(tmp, 'm10', {'SYN_MEMBERS.zip': good[: len(good) // 2]}))
    t('hashed archive rebuilt with other timestamps (same members)', False,
      case_dir(tmp, 'm11', {'SYN_HASHED.zip': zb(SYN_LISTED, time=(2027, 1, 1, 0, 0, 0))}), 'SYN_HASHED.zip')
    t('hash-only file with one byte flipped', False, case_dir(tmp, 'm12', {'SYN_BLOB.bin': flip(blob.read_bytes(), 100)}), 'SYN_BLOB.bin')
    t('another archive under the expected name', False, case_dir(tmp, 'm13', {'SYN_MEMBERS.zip': hashed.read_bytes()}))
    t('wrong file under the expected name beside a correct copy', False,
      case_dir(tmp, 'm14', {'SYN_MEMBERS.zip': blob.read_bytes(), 'good_copy.zip': good}))
    t('hashed archive verified by container SHA-256 and members', True, case_dir(tmp, 'm15', {'renamed.zip': hashed.read_bytes()}), 'SYN_HASHED.zip')

    def fetch(label, src_files, extra=(), pre=None):
        out = Path(tmp) / 'fetch_out' / label
        out.mkdir(parents=True)
        if pre:
            for n, b in pre.items():
                (out / n).write_bytes(b)
        src = case_dir(tmp, 'f_' + label, src_files)
        p = subprocess.run([sys.executable, '-I', '-B', str(fr / 'verification/fetch_external_data.py'), '--from', str(src), '--out', str(out), *extra],
                           capture_output=True, text=True)
        kept = sorted(x.name for x in out.iterdir())
        return p.returncode, kept, [l for l in p.stdout.splitlines() if l.startswith(('MISSING', 'rejected'))]

    rc, kept, lines = fetch('wrong_named', {'SYN_MEMBERS.zip': zb({**SYN_MEMBERS, first: b'x'}), 'SYN_HASHED.zip': hashed.read_bytes(), 'SYN_BLOB.bin': blob.read_bytes()})
    test('fetch: corrupted W9-type archive under the right name is not kept', False, 1 if rc or 'SYN_MEMBERS.zip' not in kept else 0, ['FAIL ' + l for l in lines])
    rc, kept, lines = fetch('all_good', {'a.zip': good, 'b.zip': hashed.read_bytes(), 'c.bin': blob.read_bytes()})
    test('fetch: correct archives under other names are found, checked and kept', True,
         0 if rc == 0 and kept == ['SYN_BLOB.bin', 'SYN_HASHED.zip', 'SYN_MEMBERS.zip'] else 1, ['FAIL ' + l for l in lines] + [str(kept)])
    rc, kept, lines = fetch('stale', {'a.zip': good, 'b.zip': hashed.read_bytes(), 'c.bin': blob.read_bytes()},
                            pre={'SYN_BLOB.bin': flip(blob.read_bytes(), 7)})
    test('fetch: a corrupted file already in the output folder is replaced', True,
         0 if rc == 0 and xa.sha_file(Path(tmp) / 'fetch_out/stale/SYN_BLOB.bin') == reg['SYN_BLOB.bin']['sha256'] else 1, ['FAIL ' + l for l in lines])
    bad = Path(tmp) / 'bad_download.bin'
    bad.write_bytes(flip(blob.read_bytes(), 9))
    rows = list(csv.DictReader(open(fr / 'provenance/EXTERNAL_FILES.csv', newline='')))
    for r in rows:
        r['url'] = bad.as_uri() if r['file'] == 'SYN_BLOB.bin' else ''
        r['required'] = 'yes' if r['file'] == 'SYN_BLOB.bin' else 'no'
    with open(fr / 'provenance/EXTERNAL_FILES.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator='\n'); w.writeheader(); w.writerows(rows)
    out = Path(tmp) / 'fetch_out/download'
    p = subprocess.run([sys.executable, '-I', '-B', str(fr / 'verification/fetch_external_data.py'), '--download', '--out', str(out)], capture_output=True, text=True)
    test('fetch: corrupted download is deleted, not kept', False, 1 if p.returncode and not any(out.iterdir()) else 0,
         ['FAIL ' + l for l in p.stdout.splitlines() if l.startswith('MISSING')])

    def assemble(label, step06_roots, release_roots):
        base = Path(tmp) / 'asm' / label
        args = []
        for k, roots in (('--step06', step06_roots), ('--release', release_roots)):
            for i, files in enumerate(roots):
                d = base / f'{k[2:]}{i}'
                for n, b in files.items():
                    (d / n).parent.mkdir(parents=True, exist_ok=True)
                    (d / n).write_bytes(b)
                args += [k, str(d)]
        out = base / 'out'
        p = subprocess.run([sys.executable, '-I', '-B', str(fr / 'provenance/build/assemble_w9_archives.py'), *args, '--out', str(out)],
                           capture_output=True, text=True)
        zips = sorted(x.name for x in out.glob('*.zip')) if out.exists() else []
        rec = json.loads((out / 'W9_ASSEMBLY_RECORD.json').read_text())['archives'] if (out / 'W9_ASSEMBLY_RECORD.json').exists() else {}
        return p.returncode, zips, rec, [l.strip() for l in p.stdout.splitlines() if 'NOT ASSEMBLED' in l or l.startswith('   ')]

    rc1, z1, rec1, _ = assemble('good1', [W9S_STEP06], [W9S_RELEASE])
    rc2, z2, rec2, _ = assemble('good2', [W9S_STEP06], [W9S_RELEASE])
    test('W9 assembly from complete originals: both archives written, verified, byte-identical on a second run', True,
         0 if rc1 == rc2 == 0 and len(z1) == 2 and rec1 == rec2 and len(rec1) == 2 else 1, [str(rec1)[:100]])
    first9 = sorted(W9S_STEP06)[0]
    rc, z, _, lines = assemble('missing', [{k: v for k, v in W9S_STEP06.items() if k != first9}], [W9S_RELEASE])
    test('W9 assembly refuses: one receipt missing from the originals', False, 1 if rc and 'W9_STEP06_EXPORT.zip' not in z else 0, ['FAIL ' + l for l in lines])
    rc, z, _, lines = assemble('conflict', [W9S_STEP06, {first9: b'{"job": "other"}\n'}], [W9S_RELEASE])
    test('W9 assembly refuses: conflicting duplicate copies of a receipt', False, 1 if rc and 'W9_STEP06_EXPORT.zip' not in z else 0, ['FAIL ' + l for l in lines])
    rc, z, _, lines = assemble('extra', [{**W9S_STEP06, 'CONF-A/receipts/STRAY.json': b'{}'}], [W9S_RELEASE])
    test('W9 assembly refuses: unexpected file in a receipts folder', False, 1 if rc and 'W9_STEP06_EXPORT.zip' not in z else 0, ['FAIL ' + l for l in lines])
    rc, z, _, lines = assemble('altered', [W9S_STEP06], [{**W9S_RELEASE, 'CHANGE_REGISTER.md': b'# edited\n'}])
    test('W9 assembly refuses: altered release file', False, 1 if rc and 'W9_v0.3_FROZEN_RELEASE_REMAINDER.zip' not in z else 0, ['FAIL ' + l for l in lines])

    def real(label, files, target):
        """Observed 'fail' only if verify_all.py exits non-zero and rejects `target` itself."""
        d = case_dir(tmp, 'e_' + label, files)
        p = subprocess.run([sys.executable, '-B', str(ROOT / 'verification/verify_all.py'), '--only', 'external', '--external', str(d)],
                           cwd=ROOT, capture_output=True, text=True)
        hits = [l for l in p.stdout.splitlines() if l.startswith('FAIL') and target in l]
        return (1 if p.returncode and hits else 0), hits

    test('verify_all --external: W9 export not supplied', False, *real('empty', {}, 'W9_STEP06_EXPORT.zip'))
    test('verify_all --external: junk under the W5 archive name', False,
         *real('junk_w5', {'W5_FINAL_MECHANISM_EVIDENCE.zip': os.urandom(1000)}, 'W5_FINAL_MECHANISM_EVIDENCE.zip: no conflicting'))
    cov = [r['member'] for r in xa.read_csv(ROOT / 'provenance/ORIGINAL_MANIFEST_COVERAGE.csv') if r['location'] == 'W9_STEP06_EXPORT.zip']
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n in cov:
            z.writestr(n, b'{}')
    test('verify_all --external: W9 export with all 6,720 paths but wrong content', False,
         *real('w9_wrong', {'W9_STEP06_EXPORT.zip': b.getvalue()}, 'W9_STEP06_EXPORT.zip: no conflicting'))


def real_archive_controls(tmp, src):
    """Damaged copies of the real W5 archives, when a folder holding them is given."""
    reg = {r['file']: r for r in xa.load_register(ROOT)}
    files = [p for p in Path(src).rglob('*') if p.is_file()]
    w5, w5a = (xa.locate(files, reg[n], xa.expected_members(ROOT, reg[n]))[0] for n in ('W5_FINAL_MECHANISM_EVIDENCE.zip', 'W5A_COMPLETE_PILOT_144.zip'))
    if not (w5 and w5a):
        print('real-archive controls not run: the W5 archives were not found in', src)
        return
    def j(name, folder):
        hit, conflicts = xa.locate([p for p in Path(folder).iterdir()], reg[name], xa.expected_members(ROOT, reg[name]))
        return (0 if hit and not conflicts else 1), ['FAIL ' + f'{f.name}: {pr[0]}' for f, pr in conflicts]
    d = case_dir(tmp, 'r1', {}); (d / 'W5A_COMPLETE_PILOT_144.zip').write_bytes(flip(w5a.read_bytes(), 1_000_000))
    test('real W5A archive with one byte flipped', False, *j('W5A_COMPLETE_PILOT_144.zip', d))
    d = case_dir(tmp, 'r2', {}); (d / 'W5A_COMPLETE_PILOT_144.zip').write_bytes(w5a.read_bytes()[:-4096])
    test('real W5A archive truncated', False, *j('W5A_COMPLETE_PILOT_144.zip', d))
    d = case_dir(tmp, 'r3', {}); (d / 'W5_FINAL_MECHANISM_EVIDENCE.zip').symlink_to(w5a)
    test('real W5A archive under the W5 archive name', False, *j('W5_FINAL_MECHANISM_EVIDENCE.zip', d))
    d = case_dir(tmp, 'r4', {}); (d / 'renamed.zip').symlink_to(w5)
    test('real W5 archive under another name is found by content', True, *j('W5_FINAL_MECHANISM_EVIDENCE.zip', d))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--external')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        external_controls(tmp)
        if a.external:
            real_archive_controls(tmp, a.external)
    with tempfile.TemporaryDirectory() as tmp:
        r = copy(tmp, 'base')
        test('undamaged copy passes', True, *run(r))

        r = copy(tmp, 'byte')
        p = r / 'data/w9/endpoints.csv'
        b = bytearray(p.read_bytes()); b[-3] = (b[-3] + 1) % 256; p.write_bytes(bytes(b))
        test('one byte of a data file altered', False, *run(r, 'checksums', 'provenance'))

        r = copy(tmp, 'deleted')
        (r / 'data/t1d/receipts/T1DM-0007.json').unlink()
        test('one T1D receipt deleted', False, *run(r, 'checksums', 't1d'))

        r = copy(tmp, 'added')
        (r / 'data/w5/extra.csv').write_text('x\n')
        test('unlisted file added', False, *run(r, 'checksums', 'provenance'))

        r = copy(tmp, 'w5_forged')
        def bump(d):
            for x in d:
                j = x['job']
                if j['stage'] == 'W5B' and j['fleet_id'] == 'Fplus' and j['port_id'] == 'Pplus':
                    x['unserved_requests'] += 1; x['completed_requests'] -= 1
                    break
        edit_json(r / 'data/w5/endpoint_table.json', bump); forge(r, 'data/w5/endpoint_table.json')
        test('W5 aligned endpoint changed, manifests forged', False, *run(r, 'checksums', 'w5'))

        r = copy(tmp, 'w4_forged')
        edit_json(r / 'results/w4/W10_REPRODUCED_ANALYSIS.json', lambda d: d['primary_interaction'].update(estimate=d['primary_interaction']['estimate'] + 1e-6))
        forge(r, 'results/w4/W10_REPRODUCED_ANALYSIS.json')
        test('reproduced W4 value shifted by 1e-6, manifests forged', False, *run(r, 'checksums', 'w4'))

        r = copy(tmp, 'w4_export_forged')
        p = r / 'data/w4/w4_job_endpoints.csv'
        rows = list(csv.DictReader(open(p, newline='')))
        rows[0]['unserved_requests'] = str(int(rows[0]['unserved_requests']) + 1)
        rows[0]['completed_requests'] = str(int(rows[0]['completed_requests']) - 1)
        with open(p, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator='\n'); w.writeheader(); w.writerows(rows)
        forge(r, 'data/w4/w4_job_endpoints.csv')
        test('W4 endpoint export changed, manifests forged', False, *run(r, 'checksums', 'w4'))

        r = copy(tmp, 'seed_forged')
        p = r / 'data/w9/endpoints.csv'
        rows = list(csv.DictReader(open(p, newline='')))
        w4seed = next(csv.DictReader(open(r / 'data/w4/w4_job_endpoints.csv', newline='')))['seed']
        for x in rows:
            if x['stage'] == 'CONF-C':
                x['seed'] = w4seed
                break
        with open(p, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator='\n'); w.writeheader(); w.writerows(rows)
        forge(r, 'data/w9/endpoints.csv')
        test('a W4 seed placed in the confirmatory W9 data, manifests forged', False, *run(r, 'checksums', 'accounting'))

        r = copy(tmp, 'claims_forged')
        p = r / 'CLAIMS_TO_EVIDENCE.csv'
        p.write_text(p.read_text().replace('15,504', '15,505', 1)); forge(r, 'CLAIMS_TO_EVIDENCE.csv')
        test('claim text altered, manifests forged', False, *run(r, 'checksums', 'register'))

        r = copy(tmp, 'table_forged')
        p = r / 'results/tables/table_w5_prespecified_effects.csv'
        p.write_text(p.read_text().replace('2.5034722222222223', '2.6034722222222223', 1)); forge(r, 'results/tables/table_w5_prespecified_effects.csv')
        test('table value altered, manifests forged', False, *run(r, 'checksums', 'tables'))

        r = copy(tmp, 'ledger_forged')
        p = r / 'data/historical/historical_execution_seed_ledger.csv'
        t = p.read_text().split('\n')
        i = next(k for k, l in enumerate(t) if l.startswith('T1D_confirmatory,'))
        f = t[i].split(','); f[3] = '0' * 64; t[i] = ','.join(f)
        p.write_text('\n'.join(t)); forge(r, 'data/historical/historical_execution_seed_ledger.csv')
        test('T1D receipt hash in the ledger altered, manifests forged', False, *run(r, 'checksums', 'ledger'))

        r = copy(tmp, 'coverage_forged')
        p = r / 'provenance/ORIGINAL_MANIFEST_COVERAGE.csv'
        t = p.read_text().split('\n')
        i = next(k for k, l in enumerate(t) if ',held_externally,' in l)
        del t[i]
        p.write_text('\n'.join(t)); forge(r, 'provenance/ORIGINAL_MANIFEST_COVERAGE.csv')
        test('one coverage row removed, manifests forged', False, *run(r, 'checksums', 'manifests'))

    ok = all(x['ok'] for x in RESULTS)
    print(f"\n{sum(x['ok'] for x in RESULTS)} of {len(RESULTS)} negative controls gave the expected outcome")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
