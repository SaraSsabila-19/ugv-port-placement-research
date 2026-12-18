"""Targeted, read-only supplement for W9 STEP 02. No simulator import or execution.
Exports only missing seed pool records, UM dependency files and selected replay metadata.
Run as a single script on the author's Ubuntu machine. No original files changed.
"""
from pathlib import Path, PurePosixPath
import hashlib,json,tempfile,zipfile,sys
H=Path.home();DL=H/'Downloads';ROOT=DL/'T1D_01B_LOCAL_fticw1yg'; W5=DL/'W5_10_release_JUaiA7'; T1D=ROOT/'T1D_02I_FINAL_qej5e4sr'
def need(x,m):
    if not x:raise RuntimeError(m)
def sha_bytes(x):return hashlib.sha256(x).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p,h):
    need(p.is_file() and sha(p)==h,'Source drift or missing: '+str(p));return json.loads(p.read_text())
old=load(W5/'W5_MAIN_RELEASE.json','542438ca67a601935f9f7072b1a88e448e0fc218840168a73417eac3ab7324be')
rel=load(T1D/'T1D_RELEASE_CANDIDATE.json','20aa73409df4577b5b3e85d710b2d9b62035ae17ef8ae5e1bdde07b242c7eef7')
exact=load(ROOT/'T1D_01B3_EXACT_POOL_REPORT.json','92706c75a2498e15bfe4f57a539c77a09a6e0fa779ef4b98555217c651f7c681')
# Read registry bindings from the authenticated new review package itself.
review=DL/'W9_STEP02_offline_update.zip';need(review.is_file(),'Download W9_STEP02_offline_update.zip first')
with zipfile.ZipFile(review) as z:
    manifest={n:h for h,n in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines())};need(all(sha_bytes(z.read(n))==h for n,h in manifest.items()),'Review ZIP manifest mismatch')
    refs=json.loads(z.read('outputs/UM_REPLAY_REFERENCES.json'));utp=json.loads(z.read('evidence/UTP_replay_references.json'))
need(len(refs)==len(utp)==12,'Replay count mismatch')
out=Path(tempfile.mkdtemp(prefix='W9_REMAINING_BINDINGS_',dir=DL));inventory=[];missing=[]
def write(name,data,origin,h):
    need(sha_bytes(data)==h,'Hash mismatch: '+origin);p=out/name;need(p.resolve().is_relative_to(out.resolve()) and not p.exists(),'Unsafe/duplicate output');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);inventory.append({'file':name,'source':origin,'sha256':h})
def add(p,h,name):
    p=Path(p)
    if not p.is_file():missing.append(str(p));return False
    need(not p.is_symlink() and p.stat().st_size<30*1024*1024,'Unsafe/oversize source '+str(p));write(name,p.read_bytes(),str(p),h);return True
print('=== EXACT HISTORICAL SEED EVIDENCE ===',flush=True)
add(exact['reconstructed_pools'],exact['reconstructed_pools_sha256'],'seeds/exact_historical_pools.json')
add(exact['collision_report'],exact['collision_report_sha256'],'seeds/previous_collision_check.json')
print('=== AUTHENTICATED UM STARTUP DEPENDENCIES ===',flush=True)
cand=Path(old['paths']['candidate']);cm=cand/'SHA256SUMS.txt';need(sha(cm)=='a966a74b2938251cca4738770808bebc83ed82f70e1e8e965040812a0080576a','Candidate manifest drift')
entries={n.removeprefix('./'):h for h,n in (line.split(None,1) for line in cm.read_text().splitlines())}
# Source dependencies and baseline metadata only, not historical simulation archives.
for n,h in sorted(entries.items()):
    p=PurePosixPath(n);need(not p.is_absolute() and '..' not in p.parts,'Unsafe candidate manifest')
    if (p.suffix=='.py' or p.name in {'BASELINE.json','SOURCE_BASELINE.json','SHA256SUMS.txt','requirements.txt','APPROVAL.json'} or ('profiles' in p.parts and p.suffix=='.json')):
        add(cand/n,h,'candidate/'+n)
bpath=cand/'technical/R18_9_isolated_integration_v1/baseline/BASELINE.json';b=load(bpath,entries[str(bpath.relative_to(cand))]);source=Path(old['paths']['um'])
for k in ('graph','registry'):
    rec=b['original_source'][k];need(isinstance(rec,dict) and 'path' in rec and 'sha256' in rec,'Unsupported source record '+k)
    p=Path(rec['path']);p=p if p.is_absolute() else source/p
    add(p,rec['sha256'],'um_source/'+p.name)
add(rel['historical_validator'],rel['historical_validator_sha256'],'validation/frozen_historical_validator.txt')
print('=== SELECTED REPLAY ARCHIVE AUTHENTICATION ===',flush=True)
verified=[]
for net,rr,cam in [('UTP',utp,T1D/'campaign'),('UM',refs,W5/'main_campaign')]:
    for r in rr:
        jid=r['execution_id'];folder=cam/'commits'/jid;rp=folder/'controller_receipt.json';rec=load(rp,r['receipt_sha256']);zp=folder/'archive.zip'
        need(rec['archive_validated'] and rec['archive_sha256']==r['archive_sha256'] and sha(zp)==r['archive_sha256'],'Replay archive identity '+jid)
        need(rec['core']['canonical_sha256']==r['canonical_sha256'],'Replay workload identity '+jid)
        with zipfile.ZipFile(zp) as z:
            members=z.namelist();fm=rec['file_manifest'];need(len(members)==len(set(members)) and set(members)==set(fm),'Archive membership '+jid)
            for name,h in fm.items():need(sha_bytes(z.read(name))==h,'Archive member '+jid+' '+name)
            # Export only small settings and canonical request files to check exact replay contracts.
            for basename in ('run_settings.json','canonical_requests.csv','run_summary.csv'):
                matches=[n for n in members if n.endswith('/'+basename) and '/results/'+jid+'/' in n];need(len(matches)==1,'Missing replay member '+jid+' '+basename)
                n=matches[0];write('replay/'+net+'/'+jid+'/'+basename,z.read(n),str(zp)+'::'+n,fm[n])
        verified.append({'network':net,'execution_id':jid,'archive_sha256':sha(zp),'verified_members':len(fm)})
        print(net,jid,'PASS',len(fm),'members',flush=True)
report={'status':'REMAINING_BINDINGS_COLLECTED_NOT_APPROVAL','missing':missing,'replay_archives_verified':verified,'inventory':inventory,'simulations_executed':0,'frozen_inputs_modified':0,'execution_authorised':False}
(out/'REPORT.json').write_text(json.dumps(report,indent=2)+'\n');(out/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+str(p.relative_to(out))+'\n' for p in sorted(out.rglob('*')) if p.is_file()))
zp=out.with_suffix('.zip')
with zipfile.ZipFile(zp,'x',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.rglob('*')):
        if p.is_file():z.write(p,str(p.relative_to(out)))
with zipfile.ZipFile(zp) as z:need(z.testzip() is None,'Export ZIP integrity')
print('STATUS:',report['status']);print('FILES:',len(inventory),'MISSING:',len(missing),'REPLAY_ARCHIVES:',len(verified));print('ZIP:',zp);print('SHA256:',sha(zp));print('Simulations executed: 0')
