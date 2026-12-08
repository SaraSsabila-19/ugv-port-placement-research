import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
SCENARIOS = ('nominal', 'academic', 'hostel')
POLICIES = ('greedy', 'hungarian')
LAYOUTS = {
    'A': (('P02','P08','P16'), (1,2,3)),
    'A_balanced': (('P02','P08','P16'), (2,2,2)),
    'B': (('P03','P08','P16'), (2,2,2)),
    'B_unequal': (('P03','P08','P16'), (1,2,3)),
}
MODELS = {'E0': (50.0,1500.0), 'E1': (292.8,1500.0),
          'E2': (50.0,1130.0), 'E3': (292.8,1130.0)}
CONDITIONS = {'soc25_n150': ('E0','E1','E2','E3'),
              'soc25_n100': ('E0','E3')}
N = 64
NAMESPACE = 'UGV-STUDY2-W1-ENERGY-SENSITIVITY-V2'
ARCHIVED_SOURCE_SHA = '2bd9209e6c71249d45aef4984566b5df9c2756ced7882990eb08fbc2a4842705'
ARCHIVED_RUNNER_SHA = 'ed9fba1dc9abb5e2d5c3afc9b7a1572a9280e8afd0f44e4fc201d84957b3fdc1'
UNCHANGED = {'UGV_BASE_AUX_POWER_W':50.0, 'UGV_IDLE_POWER_W':50.0,
             'BATTERY_CAPACITY_WH':9000.0, 'BATTERY_RESERVE_FRACTION':0.2,
             'CHARGER_EFFICIENCY':0.9, 'BATTERY_CHARGE_EFFICIENCY':0.85,
             'CHARGE_TAPER_START_SOC':0.8, 'CHARGE_TAPER_END_FRACTION':0.1,
             'PLUGGED_POWER_POLICY':'stack_on', 'UGV_HVAC_ACTIVE_POWER_W':0.0,
             'UGV_ETA':0.9, 'LOW_ENERGY_RESTART_MARGIN_WH':50.0}

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def expected_parameters(model):
    aux, bus = MODELS[model]
    return {**UNCHANGED, 'UGV_DRIVING_AUX_POWER_W':aux,
            'DWELL_AUX_POWER_W':aux, 'CHARGER_DC_POWER_W':bus}

def verify_settings(parameters, model):
    for key, expected in expected_parameters(model).items():
        need(parameters.get(key) == expected, f'{model}: invalid {key}')

def configure_energy(sim, model):
    # Must be called in a newly imported process before initialise_benchmark,
    # before any route/cache/feasibility construction. No edits to app.py.
    verify_settings(vars(sim), 'E0')
    if model != 'E0':
        aux, bus = MODELS[model]
        sim.UGV_DRIVING_AUX_POWER_W = aux
        sim.DWELL_AUX_POWER_W = aux
        sim.CHARGER_DC_POWER_W = bus
    verify_settings(vars(sim), model)

def jobs():
    replay = [dict(phase='replay', scenario=s, cell=c, algorithm=a,
                   condition=k, index=0, model='E0')
              for k in CONDITIONS for s in SCENARIOS for c in LAYOUTS for a in POLICIES]
    fresh = [dict(phase='extension', scenario=s, cell=c, algorithm=a,
                  condition=k, index=i, model=e)
             for i in range(N) for k, models in CONDITIONS.items()
             for s in SCENARIOS for c in LAYOUTS for a in POLICIES for e in models]
    return replay, fresh

def seed_candidates():
    # Draft deterministic namespace; collision check on VM is mandatory.
    # A collision is a STOP, not a redraw. No W1 seed list is frozen here.
    return [int.from_bytes(hashlib.sha256(f'{NAMESPACE}|VALIDATION|{i}'.encode()).digest()[:8], 'big') & ((1<<63)-1) for i in range(N)]

def verify_prior_seeds(prior):
    proposed = seed_candidates()
    need(len(set(proposed)) == N and not (set(proposed) & set(prior)), 'Fresh seed collision')
    return proposed

PARITY_RECORD = ('completed_requests','unserved_requests','waiting_s',
                 'queued_vehicle_seconds','shutdown_events','recovery_events',
                 'shutdown_at_end','parked_load_shed_Wh')
PARITY_SUMMARY = ('simulation_duration_s','total_low_energy_shutdown_time_s',
                  'total_distance_km','total_energy_consumed_Wh',
                  'total_energy_charged_Wh','minimum_fleet_SOC_Wh')

def check_parity(record, summary, reference_record, reference_summary):
    for field in ('trial_seed', 'canonical_sha256', 'scenario_id', 'algorithm', 'design_id'):
        need(record[field] == reference_record[field], f'Parity mismatch: {field}')
    for now, ref, keys in ((record, reference_record, PARITY_RECORD),
                            (summary, reference_summary, PARITY_SUMMARY)):
        for field in keys:
            need(math.isclose(float(now[field]), float(ref[field]), rel_tol=1e-9, abs_tol=1e-5),
                 f'Parity numeric mismatch: {field}')

def verified_model_metadata(settings_path, job):
    settings = json.loads(Path(settings_path).read_text())
    verify_settings(settings['parameters'], job['model'])
    return {'model':job['model'], 'effective_parameters':expected_parameters(job['model']),
            'run_settings_sha256':sha(settings_path)}

def extracted_backend():
    # Only pure functions are executed; no app import/network/demand simulation.
    path = BASE / 'archived_app.py'
    need(sha(path) == ARCHIVED_SOURCE_SHA, 'Archived source checksum mismatch')
    tree = ast.parse(path.read_text())
    pure_names = {'parked_energy_step','calculate_driving_energy_Wh'}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in pure_names]
    need(len(nodes) == 2, 'Missing archived energy functions')
    env = {'math':math, **expected_parameters('E0')}
    exec(compile(ast.Module(body=nodes,type_ignores=[]), str(path), 'exec'),env)
    return env

def close(actual, expected, message):
    need(math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-7), message)

def self_test():
    replay, fresh = jobs()
    need((len(replay),len(fresh)) == (48,9216), 'Wrong schedule')
    need(len({tuple(x.items()) for x in fresh}) == 9216, 'Duplicate job')
    for i in range(N):
        need(sum(j['index']==i for j in fresh)==144, 'Incomplete seed block')
    need(len(verify_prior_seeds([]))==N, 'Seed derivation failure')
    for model in MODELS:
        env=extracted_backend()
        sim=SimpleNamespace(**env)
        configure_energy(sim,model)
        env.update(vars(sim))
        park=env['parked_energy_step']; drive=env['calculate_driving_energy_Wh']
        rate=1232.5 if model in ('E0','E1') else 918.0
        result=park(2250.0,3600.0,True)
        close(result['stored_Wh'],rate,'Bulk charging')
        close(result['grid_Wh'],(50+rate/.85)/.9,'Grid energy')
        close(park(2250,3600,False)['soc_after_Wh'],2200,'Idle load')
        floor=park(1825,3600,False)
        close(floor['soc_after_Wh'],1800,'Reserve')
        close(floor['parked_load_shed_Wh'],25,'Shed load')
        close(drive(0,0,3600),MODELS[model][0],'Driving auxiliary')
        close(drive(100,360,3600),MODELS[model][0]+100*360/(.9*3600),'Traction unchanged')
        close(env['DWELL_AUX_POWER_W']*30/3600,MODELS[model][0]*30/3600,'Dwell auxiliary')
        # Integrate across the retained taper knee, compare split vs whole.
        one=park(7150,7200,True)
        first=park(7150,3600,True); second=park(first['soc_after_Wh'],3600,True)
        close(one['soc_after_Wh'],second['soc_after_Wh'],'Taper segmentation')
        close(one['grid_Wh'],first['grid_Wh']+second['grid_Wh'],'Grid segmentation')
        need(7200 < one['soc_after_Wh'] <= 9000, 'Knee crossing')
        close(park(8999,3600,True)['soc_after_Wh'],9000,'Full clamp')
        close(park(1800,3600,False)['withdrawn_Wh'],0,'Hard floor')
        try:
            verify_settings({**expected_parameters(model),'UGV_IDLE_POWER_W':292.8},model)
        except RuntimeError:
            pass
        else:
            raise RuntimeError('Wrong parked load accepted')
        print('PASS',model,'bulk Wh/h',rate,'parked W 50; driving/dwell W',MODELS[model][0])
    print('PASS: 48 historical replays + 9216 fresh; pure energy checks only')
    print('VM verification and independent approval still required.')
