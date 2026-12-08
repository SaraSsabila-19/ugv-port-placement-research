"""Pure and live-module deterministic tests; no demand or simulation launch."""
import ast
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from collections import deque
import fcntl
import energy_model as em
import runner as r

def dwell_test(engine_type, env, model):
    # Real _predict, advance and _withdraw methods. Zero-length arrival leg;
    # minimal synthetic vehicle state and only graph/terminal geometry stubs.
    for kind in ('pickup','dropoff'):
        stop=NS(kind=kind,node=1,request_id=5)
        leg=NS(phases=[],duration=0.,energy=0.,nodes=[1],distance=0.)
        state=NS(leg=leg,target=stop,leg_elapsed=0.,leg_energy=0.,dwell_remaining=None,phase_index=0,acceleration=0.)
        vr={'energy_consumed_Wh':0.,'minimum_SOC_Wh':2250.,'idle_time_s':0.}
        b=NS(stop_plan_masses=lambda m,stops:[1.,1.],vehicle_home_node=lambda m:1,
             _RESEARCH_DEPOT_CONFIGURATION=None, BATTERY_CAPACITY_WH=9000.,BATTERY_RESERVE_FRACTION=.2,
             total_energy_consumed=0.,total_idle_time=0.,RUN={'run_id':'unit','vehicle_records':{1:vr}},
             exec_q={1:deque()},G=NS(nodes={1:{'x':0.,'y':0.}}),mover_velocity={1:0.},phase={1:'idle'})
        m=NS(id=1,node=1,soc_Wh=2250.)
        e=object.__new__(engine_type); e.b=b; e.states={1:state}; e._leg=lambda *args:leg
        e.dwell_Wh=0.; e.dwell_s=0.; e.leg_execution_events=[]; finished=[]
        e._finish_stop=lambda m,t:finished.append(t)
        prediction=e._predict(m,[stop]); dwell=env['BOARDING_DWELL_S'] if kind=='pickup' else env['ALIGHTING_DWELL_S']
        em.close(prediction['duration'],dwell,'Planning dwell duration')
        em.close(prediction['energy'],em.MODELS[model][0]*dwell/3600,'Planning dwell energy')
        e.advance(m,dwell/2,0.)
        remaining=e._predict(m,[stop]); em.close(remaining['energy'],prediction['energy']/2,'Remaining planned dwell')
        e.advance(m,dwell/2,dwell/2)
        em.close(e.dwell_Wh,prediction['energy'],'Executed dwell energy')
        em.close(2250-m.soc_Wh,prediction['energy'],'Actual SOC withdrawal')
        em.close(vr['energy_consumed_Wh'],prediction['energy'],'Vehicle energy log')
        em.close(e.dwell_s,dwell,'Dwell time')
        em.close(b.total_energy_consumed,prediction['energy'],'Fleet energy log')
        em.close(vr['idle_time_s'],dwell,'Vehicle dwell time')
        r.need(finished==[dwell] and len(e.leg_execution_events)==1,'Dwell completion/log mismatch')
        print('PASS actual methods',model,kind,'planned/executed Wh',prediction['energy'])

def offline_self_test():
    em.self_test()
    tree=ast.parse((r.BASE/'archived_app.py').read_text())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine')
    cls.body=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in ('_predict','_dwell','advance','_withdraw')]
    for model in em.MODELS:
        env={'math':math,'BOARDING_DWELL_S':10.,'ALIGHTING_DWELL_S':5.,**em.expected_parameters(model)}
        exec(compile(ast.Module(body=[cls],type_ignores=[]),'archived_app.py','exec'),env)
        dwell_test(env['SharedRideEngine'],env,model)
    try: em.verify_prior_seeds([em.seed_candidates()[0]])
    except RuntimeError: pass
    else: raise RuntimeError('Collision accepted')
    print('PASS offline source-extracted tests; live VM validation still required')

def vm_self_test():
    protocol=r.checked(); digest=r.sha(r.BASE/'protocol.json')
    with (r.BASE/'execution.lock').open('a') as lock, (r.BASE/'worker.lock').open('a') as worker:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB); fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r.need(not list((r.BASE/'receipts').glob('*.json')),'VM test must precede campaign')
        offline_self_test()
        scenario=r.BASE/'nominal'; os.chdir(scenario); sys.path.insert(0,str(scenario))
        sim=r.load('w1_vm_test_simulator',scenario/'app.py')
        baseline=em.expected_parameters('E0'); em.verify_settings(vars(sim),'E0')
        for model in em.MODELS:
            for key in ('UGV_DRIVING_AUX_POWER_W','DWELL_AUX_POWER_W','CHARGER_DC_POWER_W'):
                setattr(sim,key,baseline[key])
            em.configure_energy(sim,model)
            dwell_test(sim.SharedRideEngine,vars(sim),model)
            em.close(sim.parked_energy_step(2250.,3600.,True)['stored_Wh'],1232.5 if model in ('E0','E1') else 918.,'Live bulk')
            em.close(sim.calculate_driving_energy_Wh(0,0,3600),em.MODELS[model][0],'Live driving load')
        from analyze import self_test as analysis_test
        analysis_test()
        os.chdir(r.BASE)
        r.checked()
        r.need(all(not any((r.BASE/s/'results').iterdir()) for s in r.SCENARIOS),'Unexpected raw output')
        path=r.BASE/'vm_test_receipt.json'
        if path.exists(): r.need(r.read(path)=={'protocol_sha256':digest,'status':'PASS'},'VM test receipt mismatch')
        else: r.durable(path,{'protocol_sha256':digest,'status':'PASS'})
        print('VM TEST PASS; protocol SHA256:',digest)
        print('No demand simulations launched. Independent review required before launch.')
