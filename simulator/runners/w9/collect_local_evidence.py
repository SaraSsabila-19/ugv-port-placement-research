"""Read-only source/seed handoff from existing Ubuntu paths. No imports of engine modules."""
from pathlib import Path
import hashlib,json,zipfile,sys,tempfile,shutil,csv
HOME=Path.home();DL=HOME/'Downloads';REPO=HOME/'ugv-depot-hotspot-q1';ROOT=DL/'T1D_01B_LOCAL_fticw1yg'/'T1D_02I_FINAL_qej5e4sr'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text())
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
release=ROOT/'T1D_RELEASE_CANDIDATE.json';need(sha(release)=='20aa73409df4577b5b3e85d710b2d9b62035ae17ef8ae5e1bdde07b242c7eef7','T1D release drift')
r=read(release);out=Path(tempfile.mkdtemp(prefix='W9_LOCAL_EVIDENCE_',dir=DL));inventory=[];missing=[];files={}
def add(p,expected=None,scope='observed local fingerprint'):
    p=Path(p)
    if not p.is_file() or p.is_symlink():missing.append(str(p));return
    h=sha(p);need(expected is None or h==expected,'Fingerprint mismatch: '+str(p))
    if str(p) in files:return
    need(p.stat().st_size<=20*1024*1024,'Unexpected large input: '+str(p))
    dst=out/'evidence'/h[:16]/p.name;dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.exists():shutil.copyfile(p,dst)
    need(sha(dst)==h,'Copy mismatch');files[str(p)]=str(dst.relative_to(out));inventory.append(dict(original=str(p),copy=files[str(p)],sha256=h,authentication=scope))
add(release,sha(release),'fixed T1D release')
selected={'T1D_01B3_EXACT_POOL_REPORT.json','T1D_01B3_QUALIFICATION_RECONCILIATION.json','T1D_FINAL_SEED_AUDIT.json','T1D_01B1_REPORT.json','T1D_seeds_DRAFT.csv','T1D_EXECUTION_CONTRACT_v0.2.1_DRAFT.json','W5_MAIN_RELEASE.json','w5_main_integration_check.py','w5_main_release_worker.py','w5_confirmatory_preflight.py','w5_main_campaign.py','w5a_worker_draft.py','w5a_headless_fixture_draft.py','w5a_resource_benchmark.py','w5_parallel_readiness.py','w5a_controller_validator_draft.py','w5a_integrated_controller_draft.py','w5e_queue_pressure_draft.py','production_worker.py','confirm_validate.py','pilot_validate.py','t1d_release_worker.py','t1d_controller.py','t1d_validation_adapter_DRAFT.py','t1d_replay_compare_DRAFT.py','T1D_ENVIRONMENT_LOCK.json'}
for path,h in r['protected_input_sha256'].items():
    p=Path(path)
    if p.name in selected:add(p,h,'T1D release protected map')
# Older audit report has a fingerprint printed in the supplied terminal evidence.
add(ROOT.parent/'T1D_01B3_FINAL_COVERAGE_REVIEW.json','cfab808fc5daaa3935b1f18bb618f7c60ff4f59bfce0f60084fe6bd2444c17d5','previous terminal fingerprint')
w5=DL/'W5_10_release_JUaiA7'/'W5_MAIN_RELEASE.json';need(sha(w5)=='542438ca67a601935f9f7072b1a88e448e0fc218840168a73417eac3ab7324be','W5 release drift')
# Paths previously reported by authenticated preflight; exact file hashes are observed where not separately bound.
candidate=DL/'W5_02_verified_EBiVwO'/'R18_20_W4_Confirmatory_Candidate_v1';manifest=candidate/'SHA256SUMS.txt';add(manifest)
if manifest.is_file():
    entries={}
    for line in manifest.read_text().splitlines():
        h,n=line.split(None,1);entries[n.removeprefix('./')]=h
    for name in ('historical_seed_registry.json','W4_PROTOCOL_DRAFT.json','PILOT_RELEASE.json','CONFIRM_RELEASE.json'):
        need(name in entries,'Missing W4 manifest entry '+name);add(candidate/name,entries[name],'W4 local manifest; manifest anchor pending if not in prior report')
# Seed-bearing contracts, W5 combined design and benchmark summaries.
for p in [DL/'W5_05_development_yXpswx'/'W5A_EXECUTION_CONTRACT_DRAFT.json',DL/'W5_05_development_Jo9AhC'/'W5A_EXECUTION_CONTRACT_DRAFT.json',DL/'W5_08_integration_xLKK34'/'implementation'/'W5_COMBINED_DESIGN_DRAFT.json']:
    add(p)
for base in [DL/'W5_06_benchmark_nldEB5',DL/'W5_05C2_headless_15MH4E',DL/'W5_05C3_controller_TJVrAF']:
    if not base.is_dir():missing.append(str(base));continue
    for p in sorted(base.rglob('*.json')):
        if p.is_file() and p.stat().st_size<2*1024*1024 and any(k in p.name.lower() for k in ('summary','report','seed','plan','registry','receipt','settings')):add(p)
# Exact W2 source protocol and scientific dependencies needed for adapting both networks.
w2=REPO/'revisions'/'w2_vehicle_placement_v1';protocol=w2/'protocol.json';add(protocol,r['w2_protocol_sha256'],'T1D release W2 protocol')
if protocol.is_file():
    pr=read(protocol)
    for rel,h in pr['fingerprints'].items():
        if Path(rel).name in {'runner.py','energy_model.py','flexible_depot_policy.py','charging_port_allocator.py','app.py','utp_graph.graphml','hotspot_locations.csv'}:add(w2/rel,h,'W2 protocol fingerprint')
    # runner may not be in the protocol fingerprint table; record the observed hash, not invented authentication.
    add(w2/'runner.py')
um=REPO/'revisions'/'w4_network_input_staging_v1'
if um.is_dir():
    for p in sorted(um.rglob('*')):
        if p.is_file() and p.name in {'um_graph.graphml','utp_graph.graphml','hotspot_locations.csv','derived_manifest.json','SHA256SUMS.txt','flexible_depot_policy.py','charging_port_allocator.py','runner.py','energy_model.py','app.py'}:add(p)
else:missing.append(str(um))
# Source and identity sample only: 12 UM replay receipts selected outcome-blind from the authenticated W5 inventory.
cam=w5.parent/'main_campaign';cs=cam/'campaign_summary.json';add(cs,'4143caa59d80bf53135dab8de6adc3efc6b283a1dae423a72d937a3a17853e88','T1D protected W5 campaign summary')
summary=read(cs);want={(sc,f,p) for sc in ('nominal','academic','hostel') for f in ('Fplus','Fminus') for p in ('Pplus','Pminus')};selected_receipts=[];used=set()
for jid,h in sorted(summary['receipt_sha256'].items()):
    p=cam/'commits'/jid/'controller_receipt.json';need(sha(p)==h,'W5 receipt drift')
    rec=read(p);j=rec.get('job',{})
    k=(j.get('scenario'),j.get('fleet_id'),j.get('port_id'))
    if j.get('network')=='UM' and j.get('algorithm')=='greedy' and j.get('stage')=='W5B' and k in want and j.get('seed') not in used:
        add(p,h,'W5 campaign receipt manifest');want.remove(k);used.add(j['seed']);selected_receipts.append(jid)
    if not want:break
# Do not falsely declare full coverage: report any missing replay categories and source paths.
report={'status':'OFFLINE_EVIDENCE_COLLECTED_NOT_APPROVAL','inventory':inventory,'missing':missing,'UM_replay_selected_ids':selected_receipts,'UM_replay_unfilled_cells':sorted(want),'simulations_executed':0,'frozen_inputs_modified':0}
(out/'LOCAL_EVIDENCE_INDEX.json').write_text(json.dumps(report,indent=2)+'\n')
(out/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+str(p.relative_to(out))+'\n' for p in sorted(out.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.txt'))
zp=out.with_suffix('.zip')
with zipfile.ZipFile(zp,'x',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.rglob('*')):
        if p.is_file():z.write(p,str(p.relative_to(out)))
with zipfile.ZipFile(zp) as z:need(z.testzip() is None,'ZIP integrity')
print('STATUS: OFFLINE_EVIDENCE_COLLECTED_NOT_APPROVAL');print('FILES:',len(inventory),'MISSING:',len(missing),'UM_REPLAYS:',len(selected_receipts));print('ZIP:',zp);print('SHA256:',sha(zp));print('Simulations executed: 0')
