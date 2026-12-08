#!/usr/bin/env python3
"""Check the evidence recovered on 8 December 2026 against the records that already
existed in the archive. Read-only; every archive is opened from a temporary copy.

A. UM network inputs (archive/C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip)
   - the 8 files that BASELINE.json lists under original_source, by SHA-256;
   - the file hashes inside derived_manifest.json, graph_manifest.json and
     feature_manifest.json.
B. UM static pickup access, re-derived with the original audit code
   (archive/packages/R22_UM_Regime_Audit_v1/audit_regime.py, function access()).
   It reads the UM graph and depot registry, extracts the frozen pure motion
   functions from the archived W2 application by AST (no application import, no
   simulator), and computes directed shortest paths from each depot role to the 179
   demand nodes. The resulting table is compared byte for byte with the archived
   R22D export UM/static_depot_access.csv and with the package's own
   offline_static_access.csv.
C. Technical fixture archive (archive/R18_20_W4_Confirmatory_Candidate_v1/
   technical_archive_evidence.zip)
   - container hash against the R18_20 manifests, the R18.13b independent audit and
     the R18.13b VM report;
   - ZIP integrity, member count, and for each of the 24 fixtures every per-file
     checksum and the receipt hash recorded in the VM report.
D. The original offline test named in the R18_20 README:
   test_pilot.py --archives technical_archive_evidence.zip, run on a temporary copy.

E. The original R21 source audit (archive/packages/R21_Provenance_Review_v1/tools/
   verify_sources.py), rerun with the original C2 deposit ZIP, the recovered UM archive
   and the R20 VM report. Its output is compared with the frozen evidence/source_audit.json.

Added after the second recovery delivery (8 December 2026):

F. The original R18.13b independent audit (R18_20 preflight/audit_completed.py) rerun with
   the VM report, the technical archive and the recovered R18.13b review ZIP. Its output
   is compared byte for byte with the frozen preflight/R18_13b_independent_audit.json.
G. The original C1 export verifier (verify_exports.py inside the recovered
   C1_W2_Posthoc_Reproducibility_v1_REVIEW.zip), run on a temporary extraction. Its outputs
   are compared byte for byte with the package's recorded evidence/package_self_test/.
H. The recovered development records: the completion receipt's payload hash, and the
   protocol, execution-plan and selection-freeze hashes it names. Two of those files are
   also compared with the C2 protected-object store.

Added after the C2 deposit ZIP was delivered (8 December 2026):

I. The C2 deposit container: SHA-256 against the value recorded in R22D reproduce.py,
   ZIP integrity, and a two-way member comparison with archive/C2_reproducibility_v1/.
J. The original R22D reproduce.py, which needs that container by hash, run on a
   temporary copy of the R22D package. The files it regenerates are compared byte for
   byte with the archived R22D results.

The original Stress receipt container is checked by verify_repository.py (C2 manifest)
and verify_campaigns.py (receipts and analysis).

Usage: python scripts/verify_recovered_evidence.py
Writes: results/verification/recovered_evidence.json and
        results/tables/um_static_access_rederived.csv
"""
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'archive'
UMZIP = A / 'C2_reproducibility_v1/supporting/UGV_W4_Network_Inputs_v1.zip'
TECH = A / 'R18_20_W4_Confirmatory_Candidate_v1/technical_archive_evidence.zip'
W4C = A / 'R18_20_W4_Confirmatory_Candidate_v1'
R22 = A / 'packages/R22_UM_Regime_Audit_v1'
R22D_STATIC = A / 'packages/R22D_Comparative_Evidence_v1/evidence/UM/static_depot_access.csv'
W2_APP = A / 'C2_reproducibility_v1/campaigns/W2/archived_app.py'
VM = A / 'W4_records/R18_13b_VM_20261205T034456_16387.json'
C2ZIP = A / 'containers/C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip'
C2ZIP_SHA = 'dca689ca8f5c5c95be6455f06519adc8563b944d68fd2e4ca684f71dbdab2223'
STAGE = 'w4_network_input_staging_v1/'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fsha(p):
    return sha(Path(p).read_bytes())


def check_um_inputs(z):
    out = []
    base = json.loads((W4C / 'preflight/baseline/BASELINE.json').read_text())
    for key, spec in base['original_source'].items():
        got = sha(z.read(STAGE + spec['path']))
        out.append(dict(source='BASELINE.json original_source', item=key, file=spec['path'],
                        expected=spec['sha256'], observed=got, match=got == spec['sha256']))
    dm = json.loads(z.read(STAGE + 'derived_inputs_v1/derived_manifest.json'))
    for name, digest in dm['files'].items():
        got = sha(z.read(STAGE + 'derived_inputs_v1/' + name))
        out.append(dict(source='derived_manifest.json', item=name, expected=digest, observed=got, match=got == digest))
    got = sha(z.read(STAGE + 'UM_feature_snapping_audit.csv'))
    out.append(dict(source='derived_manifest.json source_audit_sha256', item='UM_feature_snapping_audit.csv',
                    expected=dm['source_audit_sha256'], observed=got, match=got == dm['source_audit_sha256']))
    gm = json.loads(z.read(STAGE + 'graph_acquisition_v1/graph_manifest.json'))
    got = sha(z.read(STAGE + 'graph_acquisition_v1/UM_road_graph.graphml'))
    out.append(dict(source='graph_manifest.json', item='UM_road_graph.graphml', expected=gm['graph_sha256'],
                    observed=got, match=got == gm['graph_sha256']))
    fm = json.loads(z.read(STAGE + 'feature_acquisition_v1/feature_manifest.json'))
    got = sha(z.read(STAGE + 'feature_acquisition_v1/UM_features.geojson'))
    out.append(dict(source='feature_manifest.json', item='UM_features.geojson', expected=fm['features_sha256'],
                    observed=got, match=got == fm['features_sha256']))
    return out


def rederive_static(tmp, z):
    """Run the original access() function; return (result dict, csv bytes or None)."""
    src = Path(tmp) / 'um'
    z.extractall(src)
    pkg = Path(tmp) / 'R22_UM_Regime_Audit_v1'
    shutil.copytree(R22, pkg)
    code = (
        'import sys, csv, io, json\n'
        'sys.dont_write_bytecode = True\n'
        f'sys.path.insert(0, {str(pkg)!r})\n'
        'import audit_regime as ar\n'
        'from pathlib import Path\n'
        f'look, table, params = ar.access(Path({str(src / STAGE)!r}), Path({str(W2_APP)!r}))\n'
        'buf = io.StringIO()\n'
        'w = csv.DictWriter(buf, fieldnames=list(table[0]), lineterminator="\\r\\n")\n'
        'w.writeheader(); w.writerows(table)\n'
        'sys.stdout.buffer.write(buf.getvalue().encode())\n'
    )
    # Bytes, not text: text mode would turn the CSV's \r\n line endings into \n.
    proc = subprocess.run([sys.executable, '-B', '-c', code], cwd=tmp, capture_output=True)
    if proc.returncode != 0:
        return dict(status='not run', error=proc.stderr.decode(errors='replace')[-1500:]), None
    data = proc.stdout
    ref = R22D_STATIC.read_bytes()
    own = (R22 / 'offline_static_access.csv').read_bytes()
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    roles = {}
    for r in rows:
        x = roles.setdefault(r['role'], dict(within_480=0, max_s=0.0))
        x['within_480'] += int(r['within_480s'])
        x['max_s'] = max(x['max_s'], float(r['pickup_completion_s']))
    offline = json.loads((R22 / 'offline_verification.json').read_text())
    roles_match = all(roles[k]['within_480'] == v['within_480'] and roles[k]['max_s'] == v['max_s']
                      for k, v in offline['roles'].items())
    res = dict(status='reproduced' if sha(data) == sha(ref) == sha(own) and roles_match else 'mismatch',
               rows=len(rows), rederived_sha256=sha(data), r22d_export_sha256=sha(ref),
               package_offline_sha256=sha(own), byte_identical_to_r22d_export=data == ref,
               role_summary=roles, role_summary_matches_offline_verification=roles_match,
               original_app=W2_APP.relative_to(ROOT).as_posix(), original_app_sha256=fsha(W2_APP))
    try:
        import networkx
        res['networkx'] = networkx.__version__
    except Exception:
        pass
    return res, data


def check_technical():
    res = {}
    tech_sha = fsha(TECH)
    sums = {}
    for m in ['SHA256SUMS.txt', 'SHA256SUMS_R18_19.txt']:
        for line in (W4C / m).read_text().splitlines():
            if line.strip().endswith('technical_archive_evidence.zip'):
                sums[m] = line.split()[0]
    audit = json.loads((W4C / 'preflight/R18_13b_independent_audit.json').read_text())
    vm = json.loads(VM.read_text())
    res['container'] = dict(observed=tech_sha, **{f'expected_{k}': v for k, v in sums.items()},
                            expected_independent_audit=audit['zip_sha256'], expected_vm_report=vm['archive_zip_sha256'])
    res['container']['match'] = all(v == tech_sha for k, v in res['container'].items() if k.startswith('expected'))
    res['vm_report'] = dict(observed=fsha(VM), expected_independent_audit=audit['report_sha256'],
                            match=fsha(VM) == audit['report_sha256'], status=vm['status'],
                            experimental_simulations_executed=vm['experimental_simulations_executed'])
    with zipfile.ZipFile(TECH) as z:
        names = z.namelist()
        res['zip_integrity'] = z.testzip() is None and len(names) == len(set(names))
        res['members'] = dict(observed=len(names), expected=audit['total_zip_members'],
                              match=len(names) == audit['total_zip_members'])
        files_checked, bad, receipts_ok = 0, [], 0
        nameset = set(names)
        for rec in vm['completed_technical_archives']:
            i = rec['identity']
            tag = f"{i['scenario']}__{i['cell']}__{i['algorithm']}"
            prefix = f"R18_13b_VALIDATION_ONLY/{tag}/"
            for fname, digest in rec['archive_checksums'].items():
                cands = [n for n in nameset if n.startswith(prefix) and n.endswith('/' + fname)
                         and '/results/' in n]
                if len(cands) != 1:
                    bad.append(f'{tag}/{fname}: {len(cands)} candidates')
                    continue
                files_checked += 1
                if sha(z.read(cands[0])) != digest:
                    bad.append(f'{tag}/{fname}: hash differs')
            rpath = prefix + 'validation_receipt.json'
            if rpath in nameset and sha(z.read(rpath)) == rec['receipt_sha256']:
                receipts_ok += 1
            else:
                bad.append(f'{tag}: receipt hash')
        res['fixtures'] = dict(observed=len(vm['completed_technical_archives']), expected=audit['fixtures'])
        res['per_file_checksums'] = dict(checked=files_checked, expected=audit['raw_archive_file_hashes'],
                                         problems=bad[:20])
        res['receipts'] = dict(matched=receipts_ok, expected=audit['receipt_hashes'])
    res['status'] = 'verified' if (res['container']['match'] and res['vm_report']['match'] and res['zip_integrity']
                                   and res['members']['match'] and not bad
                                   and files_checked == audit['raw_archive_file_hashes']
                                   and receipts_ok == audit['receipt_hashes']) else 'mismatch'
    return res


def run_test_pilot(tmp):
    work = Path(tmp) / 'W4C'
    shutil.copytree(W4C, work)
    # The original test imports modules from its own folder, so the script directory must
    # be on sys.path; PYTHONSAFEPATH (set in some environments) would remove it.
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONSAFEPATH'}
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    proc = subprocess.run([sys.executable, '-B', str(work / 'test_pilot.py'), '--archives',
                           str(work / 'technical_archive_evidence.zip')],
                          cwd=work, capture_output=True, text=True, env=env)
    out = dict(command='python -B test_pilot.py --archives technical_archive_evidence.zip (original, unmodified)',
               returncode=proc.returncode)
    if proc.returncode == 0:
        try:
            out['result'] = json.loads(proc.stdout)
        except ValueError:
            out['stdout_tail'] = proc.stdout[-1500:]
        out['status'] = 'passed'
    else:
        out['status'] = 'failed'
        out['stderr_tail'] = proc.stderr[-2000:]
    return out


def c2_input(t):
    """The original C2 container if present; otherwise (GitHub edition) a temporary ZIP of the
    archived C2 folder, whose files are identical to the container's members."""
    if C2ZIP.is_file():
        return C2ZIP, 'original C2 deposit ZIP'
    stand = Path(t) / 'C2_members.zip'
    with zipfile.ZipFile(stand, 'w', zipfile.ZIP_DEFLATED) as z:
        base = A / 'C2_reproducibility_v1'
        for f in sorted(base.rglob('*')):
            if f.is_file():
                z.write(f, 'C2_reproducibility_v1/' + f.relative_to(base).as_posix())
    return stand, ('temporary ZIP of archive/C2_reproducibility_v1/ (the original container is not in this '
                   'edition; the script reads members by name and does not check the container hash)')


def run_r21(tmp):
    t = Path(tmp)
    c2, c2_note = c2_input(t)
    tool = t / 'verify_sources.py'
    shutil.copy2(A / 'packages/R21_Provenance_Review_v1/tools/verify_sources.py', tool)
    outp = t / 'r21_recheck.json'
    proc = subprocess.run([sys.executable, '-B', str(tool), '--c2', str(c2), '--um', str(UMZIP),
                           '--r20', str(A / 'W4_records/R20_VM_AUDIT_20261207T050823_4834.json'),
                           '--output', str(outp)], cwd=tmp, capture_output=True, text=True)
    res = dict(c2_input=c2_note,
               command='verify_sources.py --c2 <C2 input> --um UGV_W4_Network_Inputs_v1.zip '
                       '--r20 R20_VM_AUDIT_20261207T050823_4834.json (original, unmodified)',
               returncode=proc.returncode)
    if proc.returncode != 0 or not outp.exists():
        res.update(status='failed', stderr_tail=proc.stderr[-1500:])
        return res
    new = json.loads(outp.read_text())
    ref = json.loads((A / 'packages/R21_Provenance_Review_v1/evidence/source_audit.json').read_text())
    diffs = []

    def walk(x, y, path=''):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                if k not in x or k not in y:
                    diffs.append(path + '/' + k + ' (only in ' + ('frozen' if k in y else 'rerun') + ')')
                else:
                    walk(x[k], y[k], path + '/' + k)
        elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            for i, (u, v) in enumerate(zip(x, y)):
                walk(u, v, f'{path}/{i}')
        elif x != y:
            diffs.append(path)
    walk(new, ref)
    res.update(status='reproduced' if not diffs else 'differs', differences=diffs[:30],
               um_source_hashes_verified=len(new['um']['source_hashes']),
               utp_source_hashes_verified=len(new['utp']['source_hashes']))
    return res


NOT_IN_EDITION = ('The original C2 deposit ZIP is not in this edition (duplicate container; see '
                  'EDITION_EXCLUSIONS.csv). It is in the frozen private master, where this check passed.')


def check_c2_container():
    if not C2ZIP.is_file():
        return dict(status='not run', reason=NOT_IN_EDITION, expected_sha256=C2ZIP_SHA)
    res = dict(observed=fsha(C2ZIP), expected_r22d_reproduce=C2ZIP_SHA)
    with zipfile.ZipFile(C2ZIP) as z:
        res['zip_integrity'] = z.testzip() is None
        mem = [n for n in z.namelist() if not n.endswith('/')]
        diff = [n for n in mem if not (A / n).is_file() or sha(z.read(n)) != fsha(A / n)]
    have = {p.relative_to(A).as_posix() for p in (A / 'C2_reproducibility_v1').rglob('*') if p.is_file()}
    res.update(members=len(mem), members_differing=diff[:20], archived_files_not_in_container=sorted(have - set(mem))[:20])
    res['status'] = ('verified' if res['observed'] == C2ZIP_SHA and res['zip_integrity'] and not diff
                     and have == set(mem) else 'mismatch')
    return res


def run_r22d(tmp):
    if not C2ZIP.is_file():
        return dict(status='not run', reason='R22D reproduce.py requires the original C2 container by hash. ' + NOT_IN_EDITION)
    src = A / 'packages/R22D_Comparative_Evidence_v1'
    work = Path(tmp) / 'R22D'
    shutil.copytree(src, work, ignore=shutil.ignore_patterns('results'))
    (work / 'results').mkdir()
    proc = subprocess.run([sys.executable, '-B', str(work / 'reproduce.py'), str(C2ZIP)], cwd=tmp,
                          capture_output=True, text=True)
    res = dict(command='reproduce.py C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip (original, unmodified)',
               returncode=proc.returncode)
    if proc.returncode != 0:
        res.update(status='failed', stderr_tail=proc.stderr[-1500:])
        return res
    made = sorted(p.name for p in (work / 'results').iterdir())
    same = {n: (work / 'results' / n).read_bytes() == (src / 'results' / n).read_bytes() for n in made}
    res.update(regenerated=made, identical_to_archived=same,
               not_regenerated=sorted({p.name for p in (src / 'results').iterdir()} - set(made)),
               note='M8_recomputed.csv is not written by this script; it is a carried-over copy of the R22C file, '
                    'which reproduce_summaries.py reproduces via the original M8 script.')
    res['status'] = 'reproduced' if made and all(same.values()) else 'differs'
    return res


def run_r18_13b_audit(tmp):
    t = Path(tmp)
    tool = t / 'audit_completed.py'
    shutil.copy2(W4C / 'preflight/audit_completed.py', tool)
    outp = t / 'audit.json'
    proc = subprocess.run([sys.executable, '-B', str(tool), '--report', str(VM), '--archives', str(TECH),
                           '--review', str(A / 'W4_records/R18_13b_Completed_Technical_Archives_v1_REVIEW.zip'),
                           '--output', str(outp)], cwd=tmp, capture_output=True, text=True)
    res = dict(command='audit_completed.py --report <R18.13b VM report> --archives technical_archive_evidence.zip '
                       '--review R18_13b_Completed_Technical_Archives_v1_REVIEW.zip (original, unmodified)',
               returncode=proc.returncode)
    if proc.returncode != 0 or not outp.exists():
        res.update(status='failed', stderr_tail=proc.stderr[-1500:])
        return res
    frozen = W4C / 'preflight/R18_13b_independent_audit.json'
    same = outp.read_bytes() == frozen.read_bytes()
    res.update(status='reproduced' if same else 'differs', byte_identical_to_frozen=same,
               frozen=frozen.relative_to(ROOT).as_posix())
    return res


def run_c1(tmp):
    t = Path(tmp)
    with zipfile.ZipFile(A / 'C2_reproducibility_v1/supporting/C1_W2_Posthoc_Reproducibility_v1_REVIEW.zip') as z:
        z.extractall(t)
    pkg = t / 'C1_W2_reproducibility_v1'
    out = t / 'rerun'
    proc = subprocess.run([sys.executable, '-B', str(pkg / 'verify_exports.py'), '--source', str(pkg), '--out', str(out)],
                          cwd=pkg, capture_output=True, text=True)
    res = dict(command='verify_exports.py --source . --out <new folder> (original, unmodified)', returncode=proc.returncode)
    if proc.returncode != 0:
        res.update(status='failed', stderr_tail=proc.stderr[-1500:])
        return res
    ref = pkg / 'evidence/package_self_test'
    names = sorted(p.name for p in ref.iterdir() if p.is_file())
    files = {n: ((out / n).is_file() and (out / n).read_bytes() == (ref / n).read_bytes()) for n in names}
    rows = list(csv.DictReader(open(out / 'checks.csv'))) if (out / 'checks.csv').exists() else []
    res.update(status='reproduced' if all(files.values()) and set(names) == {p.name for p in out.iterdir()} else 'differs',
               outputs_identical_to_recorded_self_test=files, checks_rows=len(rows),
               w2_receipts_identical_to_archive=hashlib.sha256((pkg / 'W2_receipt_evidence/receipts.zip').read_bytes()).hexdigest()
               == fsha(A / 'C2_reproducibility_v1/campaigns/W2/receipts.zip'),
               note='Checks receipts and exported post-hoc tables; the raw extraction is not rerun and the original '
                    'port-queue extractor is not in the package.')
    return res


def check_dev_records():
    res = {}
    with zipfile.ZipFile(A / 'C2_reproducibility_v1/supporting/UGV_Development_Records_20261120.zip') as z:
        comp = json.loads(z.read('completion_receipt.json'))
        pay = comp['payload']
        canon = json.dumps(pay, sort_keys=True, separators=(',', ':')).encode()
        res['payload_sha256_match'] = sha(canon) == comp['payload_sha256']
        links = {'protocol.json': pay['protocol_sha256'], 'execution_plan.json': pay['execution_sha256'],
                 'selection_freeze.json': pay['selection_freeze_sha256']}
        res['linked_files'] = {n: sha(z.read(n)) == d for n, d in links.items()}
        store = A / 'C2_reproducibility_v1/protected_objects'
        res['in_c2_protected_objects'] = {n: (store / d).is_file() and fsha(store / d) == d for n, d in links.items()}
        res['completed_runs_recorded'] = pay['completed_runs']
    res['status'] = 'verified' if res['payload_sha256_match'] and all(res['linked_files'].values()) else 'mismatch'
    res['note'] = ('receipt_set_sha256 is not recomputed: its definition is not documented in the archive. '
                   'Development and selection records are historical context, not inputs to any reproduced number.')
    return res


def main():
    report = {}
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(UMZIP) as z:
            um = check_um_inputs(z)
            report['um_inputs'] = dict(checks=um, status='verified' if all(x['match'] for x in um) else 'mismatch')
            static, data = rederive_static(tmp, z)
        report['um_static_access'] = static
        if data is not None:
            out = ROOT / 'results/tables'
            out.mkdir(parents=True, exist_ok=True)
            (out / 'um_static_access_rederived.csv').write_bytes(data)
    report['technical_archive'] = check_technical()
    with tempfile.TemporaryDirectory() as tmp:
        report['technical_archive_test_pilot'] = run_test_pilot(tmp)
    with tempfile.TemporaryDirectory() as tmp:
        report['r21_source_audit_rerun'] = run_r21(tmp)
    with tempfile.TemporaryDirectory() as tmp:
        report['r18_13b_independent_audit_rerun'] = run_r18_13b_audit(tmp)
    with tempfile.TemporaryDirectory() as tmp:
        report['c1_export_verifier_rerun'] = run_c1(tmp)
    report['development_records'] = check_dev_records()
    report['c2_deposit_container'] = check_c2_container()
    with tempfile.TemporaryDirectory() as tmp:
        report['r22d_reproduce_rerun'] = run_r22d(tmp)
    # A check that cannot run in this edition is listed under not_run and never counted as passed.
    report['not_run'] = {k: report[k]['reason'] for k in ('c2_deposit_container', 'r22d_reproduce_rerun')
                         if report[k]['status'] == 'not run'}
    parts = [report['c2_deposit_container']['status'] in ('verified', 'not run'),
             report['r22d_reproduce_rerun']['status'] in ('reproduced', 'not run'),report['r18_13b_independent_audit_rerun']['status'] == 'reproduced',
             report['c1_export_verifier_rerun']['status'] == 'reproduced',
             report['development_records']['status'] == 'verified',report['r21_source_audit_rerun']['status'] == 'reproduced', report['um_inputs']['status'] == 'verified', report['um_static_access']['status'] == 'reproduced',
             report['technical_archive']['status'] == 'verified',
             report['technical_archive_test_pilot']['status'] == 'passed']
    report['passed'] = all(parts)
    report['passed_scope'] = ('all available checks' if report['not_run']
                              else 'all checks')
    report['simulations_run'] = 0
    o = ROOT / 'results/verification'
    o.mkdir(parents=True, exist_ok=True)
    (o / 'recovered_evidence.json').write_text(json.dumps(report, indent=2))
    print('UM inputs:', report['um_inputs']['status'], f"({sum(x['match'] for x in um)} of {len(um)} hashes)")
    print('UM static access:', static['status'], {k: static.get(k) for k in ('rows', 'byte_identical_to_r22d_export')})
    t = report['technical_archive']
    print('Technical archive:', t['status'], t['per_file_checksums']['checked'], 'files,', t['receipts']['matched'], 'receipts')
    tp = report['technical_archive_test_pilot']
    print('test_pilot.py:', tp['status'], tp.get('stderr_tail', '')[-400:])
    r21 = report['r21_source_audit_rerun']
    print('R21 source audit rerun:', r21['status'], r21.get('differences', r21.get('stderr_tail', ''))[:5] if r21['status'] != 'reproduced' else '')
    for k in ['r18_13b_independent_audit_rerun', 'c1_export_verifier_rerun', 'development_records',
              'c2_deposit_container', 'r22d_reproduce_rerun']:
        x = report[k]
        print(k + ':', x['status'], x.get('stderr_tail', '')[-300:])
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
