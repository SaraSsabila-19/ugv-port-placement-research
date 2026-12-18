"""Draft strict result-member comparator; no simulation. Controller context must be independently bound.
Historical job ID is retained for the result files; W9 TQ execution ID is wrapper metadata.
"""
import hashlib, json, zipfile
from pathlib import Path, PurePosixPath
import t1d_replay_compare_reference as ref

def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()

def load_authenticated_archive(path,receipt,expected_receipt_sha,expected_archive_sha):
    raw=Path(receipt).read_bytes();need(sha(raw)==expected_receipt_sha,'Receipt hash');r=json.loads(raw);need(r['archive_validated'] is True and r['archive_sha256']==expected_archive_sha==sha(Path(path).read_bytes()),'Archive identity');m=r['file_manifest']
    with zipfile.ZipFile(path) as z:
        names=z.namelist();need(len(names)==len(set(names)) and set(names)==set(m) and z.testzip() is None,'Archive membership');out={}
        for n in names:
            p=PurePosixPath(n);need(not p.is_absolute() and '..' not in p.parts,'Unsafe member');b=z.read(n);need(sha(b)==m[n],'Member fingerprint '+n);out[n]=b
    return r,out

def result_members(files,context):
    prefix=f"runtime/{context['scenario']}/results/{context['job_id']}/"
    out={p[len(prefix):]:b for p,b in files.items() if p.startswith(prefix)};need(out and all('/' not in p and p for p in out),'Result directory shape');return out

def compare_results(left,right,lc,rc,allow):
    need(lc['job_id']==rc['job_id'] and lc['scenario']==rc['scenario'] and lc['canonical_sha256']==rc['canonical_sha256'],'Replay context')
    a=result_members(left,lc);b=result_members(right,rc);need(set(a)==set(b),'Result membership differs')
    required={'backend_source.py','canonical_requests.csv','run_settings.json','shared_ride_model.json','headless_status.json','request_results.csv','vehicle_results.csv','leg_execution_events.csv','charging_events.csv','passenger_events.csv','requirements-freeze.txt','run_summary.csv'}|set(allow['wall_clock_columns']);need(required<=set(a),'Mandatory result member missing')
    for f,ctx in ((a,lc),(b,rc)):
        need(sha(f['canonical_requests.csv'])==ctx['canonical_sha256'],'Workload mismatch');need(sha(f['backend_source.py'])==ctx['engine_sha256'] and len(f['backend_source.py'])==ctx['engine_size'],'Source snapshot mismatch')
    kinds={}
    for n in sorted(a):
        if n=='backend_source.py':kinds[n]='authenticated_source'
        elif n in allow['wall_clock_columns']:ref.compare_csv(a[n],b[n],allow['wall_clock_columns'][n],n);kinds[n]='strict_csv_with_approved_timing_mask'
        elif n=='run_settings.json':need(ref.same(ref.normalize_settings(a[n],lc),ref.normalize_settings(b[n],rc)),'Unexpected settings difference');kinds[n]='strict_metadata'
        elif n=='shared_ride_model.json':need(ref.same(ref.normalize_model(a[n],lc),ref.normalize_model(b[n],rc)),'Unexpected model difference');kinds[n]='strict_metadata'
        elif n=='headless_status.json':need(ref.same(ref.normalize_headless(a[n],lc),ref.normalize_headless(b[n],rc)),'Unexpected completion metadata difference');kinds[n]='strict_metadata'
        else:need(a[n]==b[n],'Unapproved result difference '+n);kinds[n]='byte_identical'
    return {'status':'RESULT_MEMBER_PARITY_PASS','members_compared':len(kinds),'comparison_modes':kinds,'scope':'All members in result directory; full archive wrapper identity and any observer sidecar validated separately; no universal determinism claim.'}
