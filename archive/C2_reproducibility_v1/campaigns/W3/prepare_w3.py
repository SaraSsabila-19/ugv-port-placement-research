"""Read immutable W1 inputs only; never open W1 fresh results or acquire its locks during preparation."""
from pathlib import Path
import os
import shutil
import runner as r
import placement as d
import energy_model as em

ORIGINAL_SHA='758725d8beae316ecdfb357ea22b949c64e6262d697248fb69986d004eb04a2d'

def campaign_inputs(rev, base):
    locks=[]; protocols=[]
    for directory, dirs, files in os.walk(rev):
        dirs[:]=[x for x in dirs if x not in {'archives','receipts','results','runtime','jobs','logs','proposals','sources','__pycache__'} and (Path(directory)/x).resolve()!=base]
        for name in files:
            p=Path(directory)/name
            if name in ('execution.lock','worker.lock'): locks.append(p.resolve())
            if name.endswith('.json') and ('protocol' in name or name in ('execution_plan.json','pilot_plan.json')): protocols.append(p.resolve())
    return sorted(set(locks)),sorted(set(protocols))

def prepare_candidate(root):
    root=Path(root).resolve();base=r.BASE;rev=root/'revisions';w1=rev/'w1_energy_sensitivity_v1';w2=rev/'w2_vehicle_placement_v1'
    r.need(base.parent==rev and base.name=='w3_charging_policy_v1','Use separate revisions/w3_charging_policy_v1 directory')
    r.need(not (base/'protocol.json').exists(),'Already prepared; do not overwrite')
    r.need(shutil.disk_usage(base).free>=5*1024**3+64*1024**2,'Insufficient free disk even for preparation')
    protected={}
    def protect(path, expected=None):
        path=Path(path).resolve();r.need(path.is_file(),f'Missing {path}')
        digest=r.sha(path);r.need(expected is None or digest==expected,f'Changed input: {path}')
        r.need(str(path) not in protected or protected[str(path)]==digest,'Conflicting historical hash')
        protected[str(path)]=digest;return path
    wp=r.read(protect(w1/'protocol.json',d.W1_SHA))
    w2p=r.read(protect(w2/'protocol.json',d.W2_SHA))
    r.need(r.read(protect(w2/'protocol_checksum.json'))['sha256']==d.W2_SHA,'W2 checksum receipt')
    r.need(r.read(protect(w1/'protocol_checksum.json'))['sha256']==d.W1_SHA,'W1 checksum receipt')
    r.need(r.environment()==wp['environment'],'Not frozen environment')
    for path, digest in wp['protected_original_files'].items(): protect(path,digest)
    for name,digest in wp['fingerprints'].items(): protect(w1/name,digest)
    for path,digest in w2p['protected_original_files'].items():protect(path,digest)
    for name,digest in w2p['fingerprints'].items():protect(w2/name,digest)
    r.need(r.sha(base/'archived_app.py')==em.ARCHIVED_SOURCE_SHA,'Archived simulator mismatch')
    r.need(r.sha(base/'energy_model.py')==wp['fingerprints']['energy_model.py'],'Energy helper changed')
    locks,protocols=campaign_inputs(rev,base)
    prior_locks=sorted(set(locks+list(map(Path,wp['prior_locks']))+list(map(Path,w2p['prior_locks']))+[w1/'execution.lock',w1/'worker.lock',w2/'execution.lock',w2/'worker.lock']))
    r.need(all(p.is_file() for p in prior_locks),'Missing historical lock')
    original=r.read(protect(root/'study2_main_v1/protocol_frozen_v1.json',ORIGINAL_SHA))
    sr=original['seed_reservation'];prior=set()
    for role,count in [(sr['development_role'],sr['development_count']),(sr['heldout_role'],sr['heldout_count']),('PILOT',sr['pilot_count_excluded'])]:
        prior.update(r.derive(sr['namespace'],role,i) for i in range(count))
    fields={'seed','seeds','trial_seed','trial_seeds','development_seeds','validation_seeds','replay_seeds','random_search_seed','heldout_seeds','pilot_seeds','development_seed','validation_seed'}
    def collect(obj):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k in fields or k.endswith('_seed') or k.endswith('_seeds'):
                    if type(v)==int:prior.add(v)
                    elif isinstance(v,list):prior.update(x for x in v if type(x)==int)
                collect(v)
        elif isinstance(obj,list):
            for v in obj:collect(v)
    seed_paths=sorted(set(protocols+list(map(Path,wp['earlier_seed_sources_checked']))+list(map(Path,w2p['earlier_seed_sources_checked']))+[w1/'protocol.json',w2/'protocol.json']))
    for p in seed_paths:collect(r.read(protect(p)))
    r.need(set(wp['trial_seeds'])<=prior,'Missing W1 seeds')
    r.need(set(w2p['trial_seeds'])<=prior,'Missing W2 seeds')
    seeds=d.verify_prior_seeds(prior);replay,fresh=d.jobs();references={}
    for number,job in enumerate(replay):
        ref=wp['references'][str(wp['jobs'].index(job))]
        receipt=r.read(protect(ref['receipt'],ref['receipt_sha256']))
        r.need(receipt['record']==ref['record'],'Historical receipt differs from frozen W1 reference')
        record=ref['record'];archive=Path(record['results_dir']).resolve()
        r.need(record['design_id']==d.design_id(d.CELLS[job['cell']]) and record['trial_seed']==wp['replay_seed_pools']['soc25_n150'][0],'Reference design/seed mismatch')
        for filename,digest in receipt['archive_checksums'].items():
            r.need(Path(filename).resolve().parent==archive,'Historical checksum outside archive')
            protect(filename,digest)
        settings=r.read(protect(archive/'run_settings.json'))
        em.verify_settings(settings['parameters'],'E0')
        r.need(settings['scenario_config']['requests']==150 and settings['scenario_config']['initial_soc_range']==[.25,.25],'Replay operating point mismatch')
        d.verify_placement(settings,r.rows(archive/'vehicle_results.csv'),d.CELLS[job['cell']])
        r.need(ref['summary']==r.rows(archive/'run_summary.csv')[0],'Reference summary mismatch')
        r.need(record['canonical_sha256']==r.sha(archive/'canonical_requests.csv'),'Reference canonical mismatch')
        references[str(number)]=ref
    r.need(len(references)==r.REPLAY and len(fresh)==r.TOTAL-r.REPLAY,'Schedule mismatch')
    for folder in ('inputs','receipts','logs'):(base/folder).mkdir(exist_ok=False)
    copied=[base/name for name in ('runner.py','prepare_w3.py','energy_model.py','placement.py','validator_w3.py','test_w3.py','analyze.py','analysis_plan.json','PROTOCOL.md','archived_app.py','policy_app.py','original_allocator.py','charging_port_allocator.py')]
    src=w1/'inputs/source_manifest.json';dst=base/'inputs/source_manifest.json';manifest=r.read(src)
    r.need(r.sha(base/'original_allocator.py')==d.ORIGINAL_ALLOCATOR_SHA==manifest['original_source_sha256']['charging_port_allocator.py'],'Original allocator hash mismatch')
    manifest['w3_backend_source_sha256']=r.sha(base/'policy_app.py');manifest['w3_allocator_sha256']=r.sha(base/'charging_port_allocator.py');r.durable(dst,manifest);copied.append(dst)
    for scenario in r.SCENARIOS:
        directory=base/scenario;directory.mkdir();(directory/'results').mkdir()
        for name in manifest['original_source_sha256']:
            original=protect(w1/scenario/name,wp['fingerprints'][scenario+'/'+name]);dst=directory/name
            src=base/'policy_app.py' if name=='app.py' else base/'charging_port_allocator.py' if name=='charging_port_allocator.py' else original
            shutil.copy2(src,dst);r.need(r.sha(dst)==r.sha(src),'Copy mismatch');copied.append(dst)
    protocol={'version':1,'status':'candidate_requires_review','parent_W1_protocol_sha256':d.W1_SHA,'parent_W2_protocol_sha256':d.W2_SHA,'cells':d.CELLS,'conditions':d.CONDITIONS,'models':{'E0':em.expected_parameters('E0')},'jobs':replay+fresh,'references':references,'trial_seeds':seeds,'replay_seed_pools':{'soc25_n150':wp['replay_seed_pools']['soc25_n150']},'seed_namespace':d.NAMESPACE,'earlier_seed_sources_checked':[str(p) for p in seed_paths],'distinct_prior_seeds_checked':len(prior),'arrival_window_s':wp['arrival_window_s'],'max_sim_s':wp['max_sim_s'],'environment':r.environment(),'analysis_plan':r.read(base/'analysis_plan.json'),'protected_original_files':protected,'prior_locks':[str(p) for p in prior_locks],'fingerprints':{str(p.relative_to(base)):r.sha(p) for p in copied}}
    r.need(all(r.sha(p)==h for p,h in protected.items()),'Immutable input changed during preparation')
    r.durable(base/'protocol.json',protocol);r.durable(base/'protocol_checksum.json',{'sha256':r.sha(base/'protocol.json')})
    print('W3 CANDIDATE PREPARED:',base)
    print('Protocol SHA256:',r.sha(base/'protocol.json'))
    print('Fresh seeds:',len(seeds),'prior seeds checked:',len(prior))
    print('12 historical replays + 3072 fresh jobs. No simulations launched; W1/W2 not modified.')
