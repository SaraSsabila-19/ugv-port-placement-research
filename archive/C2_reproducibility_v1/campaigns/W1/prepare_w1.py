"""Prepare a candidate (no simulator import or simulation)."""
from pathlib import Path
import json
import shutil
import fcntl
from contextlib import ExitStack
import os

import runner as r
import energy_model as em

STRESS_SHA = '02c6d9d148f6a16da25bb5a7644d03c87166014d5092d5f815b5f87ef849b1f6'
ABLATION_SHA = 'a718e8ea5053a611981e9ee5d58974b1d50728dd86481b35b0531a2fc39bc597'
ORIGINAL_SHA = '758725d8beae316ecdfb357ea22b949c64e6262d697248fb69986d004eb04a2d'

def prepare_candidate(root):
    root = Path(root).resolve()
    base = r.BASE
    rev = root/'revisions'
    r.need(base.parent == rev and base.name == 'w1_energy_sensitivity_v1', 'Use a new dedicated revisions/w1_energy_sensitivity_v1 directory')
    r.need(not (base/'protocol.json').exists(), 'Already prepared; never overwrite')
    r.need(shutil.disk_usage(base).free >= 12*1024**3, 'Insufficient free disk')
    stress = rev/'stress_confirmation_factorial_v1'
    ab = rev/'site_port_ablation_3NPHSk'
    sel = rev/'q1_strengthening_RsCD7Y/selection_replication_lvOhKV'
    soc = rev/'soc_demand_sensitivity_P6mb32'
    protected = {}
    def protect(path, expected=None):
        path = Path(path).resolve(); r.need(path.is_file(), f'Missing {path}')
        digest = r.sha(path)
        r.need(expected is None or digest == expected, f'Changed historical file: {path}')
        r.need(str(path) not in protected or protected[str(path)] == digest, 'Historical hash conflict')
        protected[str(path)] = digest
        return path
    # Hold the known completed parents and any other discovered campaign locks.
    prior_locks = [stress/'execution.lock', stress/'worker.lock', ab/'execution.lock',
                   soc/'execution.lock', sel/'execution.lock', sel/'worker.lock']
    protocol_paths = []
    for directory, dirs, files in os.walk(rev):
        dirs[:] = [d for d in dirs if d not in {'archives','receipts','results','runtime','jobs','logs','proposals','sources','__pycache__'} and (Path(directory)/d).resolve()!=base]
        for name in files:
            p=Path(directory)/name
            if name in ('execution.lock','worker.lock'): prior_locks.append(p)
            if name.endswith('.json') and ('protocol' in name or name in ('execution_plan.json','pilot_plan.json')):
                protocol_paths.append(p)
    prior_locks = sorted(set(p.resolve() for p in prior_locks))
    with ExitStack() as stack:
        for p in prior_locks:
            lock=stack.enter_context(p.open('rb')); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sp = r.read(protect(stress/'protocol.json',STRESS_SHA))
        ap = r.read(protect(ab/'protocol.json',ABLATION_SHA))
        complete = r.read(protect(stress/'completion_receipt.json'))
        r.need(complete['completed_runs']==3852 and complete['protocol_sha256']==STRESS_SHA,'Stress completion invalid')
        r.need(len(list((ab/'receipts').glob('*.json')))==1548, 'Ablation receipt count')
        r.need(r.environment()==sp['environment'], 'Not frozen VM environment')
        for path, expected in sp['protected_original_files'].items(): protect(path,expected)
        for path, expected in ap['protected_original_files'].items(): protect(path,expected)
        for folder,p in ((stress,sp),(ab,ap)):
            for name,expected in p['fingerprints'].items(): protect(folder/name,expected)
        original=r.read(protect(root/'study2_main_v1/protocol_frozen_v1.json',ORIGINAL_SHA))
        reservation=original['seed_reservation']; prior=set()
        for role,count in [(reservation['development_role'],reservation['development_count']), (reservation['heldout_role'],reservation['heldout_count']), ('PILOT',reservation['pilot_count_excluded'])]:
            prior.update(r.derive(reservation['namespace'],role,i) for i in range(count))
        seed_fields={'seed','seeds','trial_seed','trial_seeds','development_seeds','validation_seeds','replay_seeds','random_search_seed','heldout_seeds','pilot_seeds','development_seed','validation_seed'}
        def collect(obj):
            if isinstance(obj,dict):
                for k,v in obj.items():
                    if k in seed_fields:
                        if type(v)==int: prior.add(v)
                        elif isinstance(v,list): prior.update(x for x in v if type(x)==int)
                    collect(v)
            elif isinstance(obj,list):
                for v in obj: collect(v)
        seed_paths=sorted(set(protocol_paths+list(map(Path,sp['earlier_seed_sources_checked']))+[stress/'protocol.json', ab/'protocol.json']))
        for p in seed_paths: collect(r.read(protect(p)))
        seeds=em.verify_prior_seeds(prior)
        replay,fresh=em.jobs(); references={}; seed_pools={'soc25_n150':sp['trial_seeds'],'soc25_n100':ap['trial_seeds']}
        ab_alias={'A':'A','B':'B','A_balanced':'A_sites_balanced','B_unequal':'B_sites_unequal'}
        for number,job in enumerate(replay):
            is_stress=job['condition']=='soc25_n150'
            parent,proto= (stress,sp) if is_stress else (ab,ap)
            expected={k:job[k] for k in ('scenario','cell','algorithm','index')}
            if is_stress: expected.update(phase='extension',condition='soc25_n150')
            else:
                expected['cell']=ab_alias[job['cell']]; expected['phase']='replay' if job['cell'] in ('A','B') else 'extension'
            idx=proto['jobs'].index(expected); path=parent/'receipts'/f'{idx:04d}.json'
            receipt=r.read(protect(path,complete['receipt_hashes'][path.name] if is_stress else None))
            r.need(receipt['job']==expected and receipt['protocol_sha256']==r.sha(parent/'protocol.json'),'Historical identity mismatch')
            record=receipt['record']; archive=Path(record['results_dir']).resolve()
            r.need(archive.parent==(parent/job['scenario']/'results').resolve(),'Historical archive path mismatch')
            r.need(record['trial_seed']==seed_pools[job['condition']][0] and record['design_id']==r.design_id(r.CELLS[job['cell']]),'Historical seed/layout mismatch')
            for filename,expected_hash in receipt['archive_checksums'].items():
                r.need(Path(filename).resolve().parent==archive,'Historical checksum path outside archive')
                protect(filename,expected_hash)
            settings=r.read(protect(archive/'run_settings.json'))
            em.verify_settings(settings['parameters'],'E0')
            cfg=settings['scenario_config']; r.need(cfg['requests']==r.CONDITIONS[job['condition']]['requests'] and cfg['initial_soc_range']==[.25,.25] and cfg['vehicles']==12,'Historical configuration mismatch')
            protect(archive/settings['backend_source']['snapshot_filename'],em.ARCHIVED_SOURCE_SHA)
            summary=r.rows(archive/'run_summary.csv')[0]
            r.need(record['canonical_sha256']==r.sha(archive/'canonical_requests.csv'),'Historical canonical mismatch')
            references[str(number)]={'record':record,'summary':summary,'receipt':str(path.resolve()),'receipt_sha256':r.sha(path)}
        r.need(len(references)==48 and len(fresh)==9216,'Schedule mismatch')
        for folder in ('inputs','receipts','logs'): (base/folder).mkdir(exist_ok=False)
        copied=[base/name for name in ('runner.py','prepare_w1.py','energy_model.py','test_w1.py','analyze.py','analysis_plan.json','PROTOCOL_v3.md','SOURCE_DECISION.md','archived_app.py')]
        for name in ('source_manifest.json','validator_sensitivity.py'):
            src=protect(stress/'inputs'/name,sp['fingerprints']['inputs/'+name]); dst=base/'inputs'/name
            shutil.copy2(src,dst); copied.append(dst)
        manifest=r.read(base/'inputs/source_manifest.json')
        for scenario in r.SCENARIOS:
            directory=base/scenario; directory.mkdir(); (directory/'results').mkdir()
            for name in manifest['original_source_sha256']:
                src=protect(stress/scenario/name,sp['fingerprints'][scenario+'/'+name]); dst=directory/name
                shutil.copy2(src,dst); copied.append(dst)
        r.need(r.sha(base/'archived_app.py')==em.ARCHIVED_SOURCE_SHA,'Reference source hash')
        protocol={'version':3,'status':'candidate_requires_review','cells':r.CELLS,'conditions':r.CONDITIONS,'models':{e:em.expected_parameters(e) for e in em.MODELS},'jobs':replay+fresh,'references':references,'trial_seeds':seeds,'replay_seed_pools':seed_pools,'seed_namespace':em.NAMESPACE,'earlier_seed_sources_checked':[str(p) for p in seed_paths],'distinct_prior_seeds_checked':len(prior),'arrival_window_s':1800,'max_sim_s':14400,'environment':r.environment(),'analysis_plan':r.read(base/'analysis_plan.json'),'protected_original_files':protected,'prior_locks':[str(p) for p in prior_locks],'fingerprints':{str(p.relative_to(base)):r.sha(p) for p in copied}}
        r.need(all(r.sha(p)==d for p,d in protected.items()),'Historical input changed during preparation')
        r.durable(base/'protocol.json',protocol)
        r.durable(base/'protocol_checksum.json',{'sha256':r.sha(base/'protocol.json')})
        print('CANDIDATE PREPARED:',base)
        print('Protocol SHA256:',r.sha(base/'protocol.json'))
        print('Fresh seeds:',len(seeds),'prior seeds checked:',len(prior))
        print('48 historical replays + 9216 fresh jobs. No simulations launched.')
