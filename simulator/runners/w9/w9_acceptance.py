"""Independent candidate acceptance/analysis from complete committed archives only.
Never runs an engine; never creates an author approval or active acceptance file.
"""
import json,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from w9_stage_control import check_stage_registry,verify_campaign,audit_commit,durable,sha,read,need,STAGE_FILES
from w9_prediction import predict
from w9_analysis import analyze_a,analyze_c
from w9_workloads import bind
from w9_design import threshold

def candidate(root,binding,campaign,stage,out):
    from w9_guarded_preparation import check_manifest
    check_manifest(root);need(stage in STAGE_FILES,'Stage');sd=campaign/stage;done=read(sd/'COMPLETE.json');need(done['status']=='W9_STAGE_COMPLETE_ACCEPTANCE_PENDING' and done['stage']==stage,'Stage not complete')
    rows=sum([read(binding/n) for n in STAGE_FILES[stage]],[]);check_stage_registry(root,binding,stage,rows);need(done['jobs']==len(rows),'Incomplete campaign');verify_campaign(sd,done,rows);need(not out.exists(),'Fresh analysis directory required');out.mkdir();results=[]
    trace_checks=[]
    for j in rows:
        r,x=audit_commit(sd/'commits'/j['job_id'],j,done['release_sha256']);need(x['routing_guard']['routing_graph_rejections']==0 and x['routing_guard']['guard_restored'] is True,'Routing check failed');need(x['direction_audit']['wrong_way_max_m']==0,'Direction check failed');results.append(x)
        if stage=='TQ' and j['category']=='TQ_COVERAGE' and j['model']=='ESOGU':
            import networkx as nx, csv,io
            from w9_energy_trace import verify
            from t1d_direction_audit import simple_graph
            prefix=f"runtime/{j['scenario']}/results/{j['job_id']}/";gfile='utp_graph.graphml' if j['network']=='UTP' else 'UM_road_graph.graphml'
            with zipfile.ZipFile(sd/'commits'/j['job_id']/'archive.zip') as z:
                settings=json.loads(z.read(prefix+'run_settings.json'));gbytes=z.read(f"runtime/{j['scenario']}/{gfile}");need(__import__('hashlib').sha256(gbytes).hexdigest()==settings['input_files']['road_graph']['sha256'],'Trace graph fingerprint');graph=simple_graph(nx.parse_graphml(gbytes.decode('utf-8-sig'),node_type=int));ledger=list(csv.DictReader(io.StringIO(z.read(prefix+'leg_execution_events.csv').decode('utf-8-sig'))))
                audit=verify(x['ESOGU_energy_trace']['samples'],settings['parameters'],graph,ledger);need(audit==x['ESOGU_energy_trace']['verification'],'Trace verification mismatch');trace_checks.append({'job_id':j['job_id'],'network':j['network'],'scenario':j['scenario'],'soc_milli':j['soc_milli'],**audit})
    accept={**done,'status':'CANDIDATE_NOT_AUTHORISED','stage':stage,'author_acceptance_required':True}
    if stage=='TQ':
        need(len(rows)==128 and sum(r['category']=='TQ_REPLAY' for r in rows)==48,'TQ scope')
        for x in results:
            if x['wrapper_job']['category']=='TQ_REPLAY':need(x['replay_parity']['status']=='RESULT_MEMBER_PARITY_PASS','Replay failed')
        from w9_design import validate_tq_coverage,NETS,MODELS
        validate_tq_coverage(rows);fresh=[x for x in results if x['wrapper_job']['category']=='TQ_COVERAGE']
        counters=('prediction_unavailable_insertions','baseline_unavailable_pairs')
        wiring={}
        for n in NETS:
            for m in MODELS:
                low=[x['diagnostics'] for x in fresh if x['wrapper_job']['network']==n and x['wrapper_job']['model']==m and x['wrapper_job']['soc_milli']==210]
                high=[x['diagnostics'] for x in fresh if x['wrapper_job']['network']==n and x['wrapper_job']['model']==m and x['wrapper_job']['soc_milli'] in (600,1000)]
                need(low and high,'Missing counter coverage');need(any(sum(x[k] for k in counters)>0 for x in low),'No low-SOC counter response: investigate');need(all(sum(x[k] for k in counters)==0 for x in high),'High-SOC counter nonzero: technical review required')
                wiring[n+'|'+m]={'low_counts':[{k:x[k] for k in counters} for x in low],'high_counts':[{k:x[k] for k in counters} for x in high]}
        pairs={}
        for x in results:
            j=x['wrapper_job']
            if j['category']=='TQ_REPLAY':pairs.setdefault(j['network']+'|'+str(j['slot']),{})[j['override_mode']]=x['wall_s']
        need(len(pairs)==24 and all(set(x)=={'absent','nominal_observed'} for x in pairs.values()),'Replay timing pairs')
        need(all(any(x['network']==n and x['scenario']==sc and x['soc_milli']==600 and x['samples']>=1 for x in trace_checks) for n in NETS for sc in ('nominal','academic','hostel')),'Missing high-SOC ESOGU completed-leg energy trace')
        peak=max(x['peak_worker_rss_bytes'] for x in results);need(0<peak<=4*1024**3,'Invalid peak RSS')
        accept.update(proposed_status='TQ_ACCEPTED',replays=48,coverage_jobs=80,worker_wall_s=[x['wall_s'] for x in results],observer_wall_time_pairs=pairs,peak_worker_rss_bytes=peak,counter_wiring=wiring,effect_analysis=False,ESOGU_energy_trace_checks=trace_checks)
    elif stage=='CAL':
        data=[x['diagnostics'] for x in results]
        try:pred=predict(data)
        except (ValueError,KeyError,TypeError,RuntimeError) as e:
            durable(out/'CALIBRATION_STOP.json',{'status':'CALIBRATION_FAILED_EXECUTION_BLOCKED','reason':str(e),'author_acceptance_required':True});raise
        aa=bind(threshold(pred),read(binding/'WORKLOAD_MANIFEST.json'));durable(out/'PREDICTION_CANDIDATE.json',pred);durable(out/'CONF_A_BOUND_CANDIDATE.json',aa)
        accept.update(proposed_status='CAL_ACCEPTED_PREDICTION_FINGERPRINTED',prediction_sha256=sha(out/'PREDICTION_CANDIDATE.json'),conf_a_sha256=sha(out/'CONF_A_BOUND_CANDIDATE.json'),conf_a_jobs=len(aa),conf_c_jobs=3072,charging_Wh=sum(v['charged_Wh'] for x in data for v in x['vehicles']))
    elif stage=='CONF-A':
        durable(out/'E9_A_ANALYSIS.json',analyze_a([x['diagnostics'] for x in results],read(binding/'PREDICTION.json')));accept.update(proposed_status='CONF_A_ANALYSIS_COMPLETE_REVIEW_PENDING',A_jobs=len(rows),analysis_sha256=sha(out/'E9_A_ANALYSIS.json'))
    elif stage=='CONF-C':
        durable(out/'E9_C_ANALYSIS.json',analyze_c([x['diagnostics'] for x in results]));accept.update(proposed_status='CONF_C_ANALYSIS_COMPLETE_REVIEW_PENDING',C_jobs=len(rows),analysis_sha256=sha(out/'E9_C_ANALYSIS.json'))
    durable(out/'ACCEPTANCE_CANDIDATE.json',accept);return accept
if __name__=='__main__':
    if len(sys.argv)!=6:raise SystemExit('Usage: w9_acceptance.py ROOT BINDING CAMPAIGN STAGE NEW_OUTPUT')
    _,root,binding,campaign,stage,out=sys.argv;print(json.dumps(candidate(Path(root).resolve(),Path(binding).resolve(),Path(campaign).resolve(),stage,Path(out).resolve()),sort_keys=True))
