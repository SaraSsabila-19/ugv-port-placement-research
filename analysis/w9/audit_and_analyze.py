from pathlib import Path
import zipfile,json,hashlib,csv,io,sys,math,collections
import numpy as np
from scipy.stats import t,beta
root=Path(__file__).parent
sys.path.insert(0,str(root/'frozen_sources/code'))
import w9_analysis as frozen
import w9_design as design
sha=lambda b:hashlib.sha256(b).hexdigest()
def check(x,msg):
 if not x:raise ValueError(msg)
def onecsv(s):
 r=list(csv.DictReader(io.StringIO(s)));check(len(r)==1,'summary rows');return r[0]
export=root.parent/'W9_STEP07_ANALYSIS_INPUTS_20261215_161950 (Copy).zip'
prior=root.parent/'W9_STEP06_CONF_REVIEW_HANDOFF.zip'
check(sha(prior.read_bytes())=='3da42dd9d47a69c75fe4dbde1f30094bc290ee4f8b014a584d8d0bc6bfb930aa','prior hash')
rows={'CONF-A':[],'CONF-C':[]}; summary=[]; seen=set(); max_energy=0; max_distance=0; max_withdraw=0; max_charge=0; min_soc=math.inf; max_duration=0; total_unserved=0
with zipfile.ZipFile(export) as z,zipfile.ZipFile(prior) as h:
 mf=dict((n,d) for d,n in (l.split('  ',1) for l in z.read('SHA256SUMS.txt').decode().splitlines()))
 check(len(z.namelist())==len(set(z.namelist()))==len(mf)+1 and set(z.namelist())==set(mf)|{'SHA256SUMS.txt'},'export inventory')
 for n,d in mf.items():
  if n!='confirmatory_outcomes.jsonl':check(sha(z.read(n))==d,n)
 for n in z.namelist():
  if n.startswith('step06_metadata/'):check(z.read(n)==h.read(n.removeprefix('step06_metadata/')),'metadata mismatch '+n)
 freeze=json.loads(h.read('AUTHOR_PROTOCOL_FREEZE.json'))
 check(sha(z.read('frozen_sources/W9_v0.3_PROTOCOL_DRAFT.md'))==freeze['protocol_sha256'],'protocol')
 fm=z.read('frozen_sources/SHA256SUMS.txt');check(sha(fm)==freeze['source_manifest_sha256'],'frozen manifest')
 fs=dict((n,d) for d,n in (l.split('  ',1) for l in fm.decode().splitlines()))
 for n in z.namelist():
  if n.startswith('frozen_sources/') and not n.endswith('/SHA256SUMS.txt'):check(fs[n.removeprefix('frozen_sources/')]==sha(z.read(n)),'source '+n)
 pred=json.loads(h.read('PREDICTION.json')); reg={j['job_id']:j for s in rows for j in json.loads(h.read(s.replace('-','_')+'_BOUND.json'))}
 complete={s:json.loads(h.read(s+'/COMPLETE.json')) for s in rows}
 digest=hashlib.sha256(); nfiles=0
 with z.open('confirmatory_outcomes.jsonl') as f:
  for line in f:
   digest.update(line); a=json.loads(line); jid=a['job_id'];j=reg[jid];stage=j['stage'];check(jid not in seen and a['job']==j,jid+' identity');seen.add(jid)
   raw=h.read(f'{stage}/receipts/{jid}.json');r=json.loads(raw);check(sha(raw)==complete[stage]['receipt_sha256'][jid] and r['job']==j and r['archive_validated'] is True and a['archive_sha256']==r['archive_sha256'],jid+' receipt')
   for n,v in a['files'].items():check(sha(v.encode())==a['file_sha256'][n]==r['file_manifest'][n],jid+' '+n);nfiles+=1
   w=json.loads(a['files']['worker_result.json']);d=w['diagnostics']; c=w['terminal']['core']; hist=w['terminal']['historical']; un=d['unserved'];get=lambda x:next(v for k,v in a['files'].items() if k.endswith('/'+x))
   s=onecsv(get('run_summary.csv')); settings=json.loads(get('run_settings.json')); st=json.loads(get('headless_status.json'))
   check(w['identity']==r['identity'] and w['wrapper_job']==j and all(d[k]==v for k,v in j.items()),jid+' worker')
   check(type(un)==int and 0<=un<=150 and un==c['unserved_requests']==hist['unserved_requests']==int(s['uncompleted_requests']) and 150-un==c['completed_requests']==hist['completed_requests']==int(s['completed_requests'])==st['completed_requests'] and int(s['spawned_requests'])==150,jid+' endpoint')
   check(int(s['expired_while_waiting_requests'])+int(s['expired_after_assignment_requests'])+int(s['other_uncompleted_requests'])==un,jid+' expiration')
   check(settings['canonical_workload']['sha256']==j['canonical_sha256']==c['canonical_sha256']==hist['canonical_sha256'] and settings['canonical_workload']['request_count']==150,jid+' workload')
   check(settings['parameters']['UGV_C_RR']==({'E0':.012,'ESOGU':.02823}[j['model']]) and float(s['initial_soc_low'])==float(s['initial_soc_high'])==j['soc_milli']/1000 and int(s['trial_seed'])==j['seed'],jid+' parameter')
   check(w['status']=='CANDIDATE_TERMINAL_PASS' and st['status']=='completed' and w['routing_guard']['routing_graph_rejections']==0 and w['direction_audit']['wrong_way_max_m']==0 and w['direction_audit']['routing']=='directed',jid+' terminal/routing')
   check(len(d['vehicles'])==len({v['vehicle_id'] for v in d['vehicles']})==12,jid+' vehicles')
   wd=sum(v['withdrawn_Wh'] for v in d['vehicles']); ch=sum(v['charged_Wh'] for v in d['vehicles']); min_soc=min(min_soc,c['minimum_soc_Wh'],*(v['minimum_SOC_Wh'] for v in d['vehicles'])); max_energy=max(max_energy,c['max_leg_energy_error_Wh']); max_distance=max(max_distance,w['direction_audit']['maximum_distance_error_m']);max_duration=max(max_duration,c['duration_s']);max_withdraw=max(max_withdraw,abs(wd-float(s['total_battery_withdrawn_Wh'])));max_charge=max(max_charge,abs(ch-float(s['total_energy_charged_Wh'])));total_unserved+=un
   rows[stage].append(d);summary.append({**j,'unserved':un,'withdrawn_Wh':wd,'charged_Wh':ch,'grid_Wh':float(s['total_grid_import_Wh']),'distance_km':float(s['total_distance_km']),'shutdown_events':int(s['total_low_energy_shutdown_events']),'prediction_unavailable_insertions':d['prediction_unavailable_insertions'],'baseline_unavailable_pairs':d['baseline_unavailable_pairs']})
 check(digest.hexdigest()==mf['confirmatory_outcomes.jsonl'],'outcome stream hash');check(seen==set(reg),'coverage')
 print('Verified',len(seen),nfiles,flush=True)
 report={'jobs':len(seen),'export_members':len(mf),'selected_files_authenticated':nfiles,'frozen_sources_verified':sum(n.startswith('frozen_sources/') for n in mf),'total_unserved':total_unserved,'min_soc_Wh':min_soc,'max_leg_energy_error_Wh':max_energy,'max_route_distance_error_m':max_distance,'max_withdrawal_summary_discrepancy_Wh':max_withdraw,'max_charging_summary_discrepancy_Wh':max_charge,'max_duration_s':max_duration,'new_simulations':0,'raw_archives_verified_locally_reported':6720}
 print(report,flush=True)
 for name,data in [('audit',report),('A',frozen.analyze_a(rows['CONF-A'],pred)),('C',frozen.analyze_c(rows['CONF-C']))]:
  (root/(name+'.json')).write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n')
 with (root/'endpoints.csv').open('w',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=list(summary[0]));wr.writeheader();wr.writerows(summary)
 print('FROZEN ANALYSIS COMPLETE',flush=True)
