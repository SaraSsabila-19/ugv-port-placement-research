"""Read-only independent audit of retained R18.13b evidence. Standard library only."""
import argparse, csv, hashlib, itertools, json, math, zipfile
from pathlib import Path
from collections import Counter

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def close(a,b,tol=1e-5): return math.isclose(float(a),float(b),abs_tol=tol,rel_tol=0)
def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
S=['nominal','academic','hostel']; C=['A','A_balanced','A_proportional','A_balanced_unequal_fleet']; A=['greedy','hungarian']

def audit(report,archive,review):
    rb=Path(report).read_bytes(); ab=Path(archive).read_bytes(); d=json.loads(rb)
    need(sha(rb)=='117f1844d580ac7a90e854045314db82b3013486d9f78d129f8bd1799a23dcca','Report hash differs from VM log')
    need(sha(ab)==d['archive_zip_sha256']=='c2b7529dc19ce738e3da61f8c2461c109ac4012f614d88993ac4765deb9d9591','ZIP hash differs from VM log')
    need(d['status']=='COMPLETED_TECHNICAL_ARCHIVES_PASS_EXPERIMENTS_BLOCKED','Status')
    need(all(d[k] is False for k in ('simulation_authorised','runtime_enabled','production_campaign_runner_executed')) and d['experimental_simulations_executed']==d['legacy_replays_executed']==0,'Scope')
    with zipfile.ZipFile(review) as rz, zipfile.ZipFile(archive) as z:
        root='R18_13b_completed_archive_v1/'
        def rread(n): return rz.read(root+n)
        need(sha(rread('evidence/live_R18_13a.json'))==d['staging_audit']['report_sha256'],'Prior report mismatch')
        prior=json.loads(rread('evidence/live_R18_12.json'))
        prev={(r['scenario'],r['cell'],r['algorithm']):r for r in prior['bounded_engine_fixtures']}
        recs=d['completed_technical_archives']; expected=set(itertools.product(S,C,A))
        keys=[tuple(r['identity'][k] for k in ('scenario','cell','algorithm')) for r in recs]
        need(len(keys)==len(set(keys))==24 and set(keys)==expected,'Incomplete fixture design')
        need(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'ZIP integrity')
        members=set(); count=0; receipts=set(); maxima=[]; mins=[]; errors=[]; totalreq=0; totalveh=0; totallegs=0; charges=0; peaks=Counter(); neg=Counter(); snapshots=0; balance=[]
        for r,(s,c,a) in zip(recs,keys):
            tag=f'{s}__{c}__{a}'; base=f'R18_13b_VALIDATION_ONLY/{tag}/'; prefix=base+f'{s}/results/R18.13B-TECHNICAL-ONLY/'
            def get(n): return z.read(prefix+n)
            def js(n): return json.loads(get(n))
            def rows(n): return list(csv.DictReader(get(n).decode('utf-8-sig').splitlines()))
            profile=json.loads(rread(f'R18_9_isolated_integration_v1/baseline/profiles/{s}__{c}.json'))
            i=r['identity']; need(i['profile_sha256']==sha(canonical(profile)) and i['network_id']=='UM' and i['routing_mode']=='directed' and i['baseline_id']==profile['baseline_id'] and i['approval_id']=='R18.9-APPROVAL-20261204' and i['validation_only'] is True and i['simulation_authorised'] is False,tag+' identity')
            for k,n in [('wiring_script_sha256','check_engine_fixtures.py'),('completed_archive_checker_sha256','check_completed_archives.py'),('fixture_implementation_sha256','completed_archive.py')]: need(i[k]==sha(rread(n)),tag+' script hash')
            hashes=r['archive_checksums']; need(len(hashes)==r['archive_files']==26,tag+' member count')
            for n,h in hashes.items():
                need('/' not in n and sha(get(n))==h,tag+' file hash '+n); members.add(prefix+n); count+=1
            for n in ['fixture_report.json','validation_receipt.json','validation_source_expectation.json',f'{s}/app.py',f'{s}/charging_port_allocator.py',f'{s}/flexible_depot_policy.py']: members.add(base+n)
            recb=z.read(base+'validation_receipt.json'); rec=json.loads(recb); rh=sha(recb)
            need(rh==r['receipt_sha256'] and rh not in receipts,tag+' receipt hash'); receipts.add(rh)
            need(json.loads(z.read(base+'fixture_report.json'))==r and rec['identity']==i and rec['archive_checksums']==hashes,tag+' receipt content')
            need(rec['kind']=='R18.13B_COMPLETED_TECHNICAL_FIXTURE' and rec['fixture_completed'] is True and rec['experimental_completion'] is False and rec['validation_only'] is True and rec['simulation_authorised'] is False,tag+' receipt scope')
            need(sha(z.read(base+f'{s}/app.py'))==sha(get('backend_source.py'))==i['guarded_app_sha256']==prior['guarded_app_sha256'],tag+' backend snapshot')
            settings=js('run_settings.json'); status=js('headless_status.json'); ports=js('charging_port_stats.json'); cfg=settings['research_configuration']; homes=profile['initial_vehicle_home_ids']; p=profile['charging_ports_by_station']
            need(settings['network_validation']==i and status['status']=='completed' and status['error'] is None and settings['algorithm']==status['algorithm']==a,tag+' status')
            need(settings['execution']['max_sim_s']==1200 and status['simulation_time_s']==r['duration_s'] and status['simulation_time_s']<=1200,tag+' bound')
            need(settings['scenario_config']=={'initial_soc_range':[.25,.25],'requests':1,'vehicles':12},tag+' fixture config')
            for k,n in [('road_graph','graph'),('hotspots','hotspots'),('depot_registry','registry')]: need(settings['input_files'][k]['sha256']==profile[n]['sha256'],tag+' input metadata')
            need(sha(get('requirements-freeze.txt'))=='01c6f428bf006f18b6d2658abb7c4cea94439540423d2360396f1508ac39be4d' and len(get('requirements-freeze.txt').splitlines())==43,tag+' freeze')
            need(sha(z.read(base+f'{s}/charging_port_allocator.py'))==cfg['charging_allocator_sha256'],tag+' allocator')
            need(cfg['initial_vehicle_parking_ids']==homes and cfg['charging_ports_by_station']==ports['research_charger_ports']==p and sha(canonical(cfg))==settings['research_configuration_sha256'],tag+' placement/ports')
            q=rows('request_results.csv'); w=rows('canonical_requests.csv'); ass=rows('assignment_events.csv'); v=sorted(rows('vehicle_results.csv'),key=lambda x:int(x['vehicle_id'])); l=rows('leg_execution_events.csv'); ch=rows('charging_events.csv'); ss=rows('run_summary.csv')[0]; stops=rows('passenger_events.csv')
            need(len(q)==len(w)==len(ass)==1 and q[0]['request_completed']=='1' and q[0]['maximum_wait_violation']=='0' and status['completed_requests']==int(ss['completed_requests'])==1 and int(ss['uncompleted_requests'])==0,tag+' requests')
            need(w[0]=={'request_id':'1','pickup_node':'475484761','dropoff_node':'5738067756','arrival_time_s':'0.0','max_wait_s':'480'} and sha(get('canonical_requests.csv'))==r['canonical_sha256'],tag+' canonical')
            need([int(x['vehicle_id']) for x in v]==list(range(1,13)) and [x['home_depot_id'] for x in v]==homes,tag+' fleet')
            need([x['event'] for x in stops]==['pickup','dropoff'] and 0<=float(q[0]['pickup_time_s'])<=480 and float(q[0]['pickup_time_s'])<float(q[0]['dropoff_time_s'])<=status['simulation_time_s'],tag+' request lifecycle')
            need(len(l)==r['legs']==2,tag+' leg count'); er=max(abs(float(x['predicted_driving_energy_Wh'])-float(x['executed_driving_energy_Wh'])) for x in l); need(er<=1e-5 and close(er,r['max_leg_energy_error_Wh']),tag+' leg energy')
            for x in v:
                b=abs(2250+float(x['energy_charged_Wh'])-float(x['energy_consumed_Wh'])-float(x['final_SOC_Wh'])); balance.append(b); need(b<=1e-5 and 1800-1e-5<=float(x['minimum_SOC_Wh'])<=float(x['final_SOC_Wh'])+1e-5<=9000+1e-5,tag+' battery')
            mn=min(float(x['minimum_SOC_Wh']) for x in v); need(close(mn,r['minimum_soc_Wh']),tag+' minimum SOC')
            g=1000*math.fsum(float(x['grid_energy_kWh']) for x in ch); b=math.fsum(float(x['energy_charged_Wh']) for x in ch)
            need(close(g,r['grid_Wh']) and close(b,r['battery_charged_Wh']) and close(g,ss['total_grid_import_Wh']) and close(b,ss['total_energy_charged_Wh']),tag+' charging ledger')
            peak=ports['charging_queue_statistics']['peak_occupancy']; need(set(peak)==set(p) and all(0<=peak[k]<=p[k] for k in p),tag+' port peak')
            for x in rows('vehicle_soc_snapshots.csv'):
                need(float(x['SOC_Wh'])>=float(x['reserve_SOC_Wh'])-1e-5,tag+' sampled reserve'); snapshots+=1
            pr=prev[s,c,a]; need(close(g,pr['grid_Wh']) and close(b,pr['battery_charged_Wh']) and close(mn,pr['minimum_soc_Wh']) and close(q[0]['pickup_time_s'],pr['pickup_time_s']) and close(q[0]['dropoff_time_s'],pr['dropoff_time_s']),tag+' R18.12 numerical parity')
            neg.update(r['negative_controls']); totalreq+=len(q); totalveh+=len(v); totallegs+=len(l); charges+=len(ch); mins.append(mn); errors.append(er); peaks[sum(peak.values())]+=1; maxima.append(status['simulation_time_s'])
        need(members==set(z.namelist()),'Unexpected ZIP members')
        need(len(neg)==9 and all(v==24 for v in neg.values()),'Negative control report counts')
    return dict(status='INDEPENDENT_TECHNICAL_ARCHIVE_AUDIT_PASS',report_sha256=sha(rb),zip_sha256=sha(ab),fixtures=len(keys),raw_archive_file_hashes=count,total_zip_members=len(members),receipt_hashes=len(receipts),requests=totalreq,vehicles=totalveh,legs=totallegs,charging_sessions=charges,negative_controls_reported=sum(neg.values()),negative_control_counts=dict(neg),minimum_SOC_Wh=min(mins),maximum_leg_error_Wh=max(errors),maximum_battery_balance_residual_Wh=max(balance),sampled_soc_rows=snapshots,peak_station_occupancy_sum_counts=dict(peaks),simulation_duration_s=sorted(set(maxima)),r18_12_numerical_matches=24,experimental_simulations_executed=0,legacy_replays_executed=0,production_runner_validated=False,simulation_authorised=False)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--archives',required=True);p.add_argument('--review',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();result=audit(a.report,a.archives,a.review)
    with a.output.open('x') as f: json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))
