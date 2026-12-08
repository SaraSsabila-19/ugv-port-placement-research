"""Source-extracted tests plus actual imported W2 module tests (no simulation)."""
import ast
import copy
import fcntl
import hashlib
import json
import math
import os
import sys
from types import SimpleNamespace
import runner as r
import placement as d
import energy_model as em

def rejects(call):
    try:call()
    except (ValueError,RuntimeError,AssertionError):return
    raise RuntimeError('Invalid configuration accepted')

def exercise(sim):
    for name,cell in d.CELLS.items():
        expected=d.initial_ids(cell);ports=dict(zip(d.SITES,cell['counts']))
        sim.RESEARCH_CHARGER_PORT_COUNTS=ports
        sim.configure_research_depots(d.SITES,expected)
        actual=sim.get_depot_allocation(12)
        r.need([v['parking_id'] for v in actual]==expected,'Actual allocation mismatch')
        r.need(sim._research_charger_port_mapping()==ports,'Actual port mapping mismatch')
        rejects(lambda:sim.get_depot_allocation(11))
        rejects(lambda:sim.configure_research_depots(d.SITES,expected[:-1]))
        rejects(lambda:sim.configure_research_depots(d.SITES,expected[:-1]+['OTHER']))
        print('PASS placement',name,cell['counts'],cell['fleet'])

def metadata_test():
    for cell in d.CELLS.values():
        ids=d.initial_ids(cell); counts=dict(zip(d.SITES,cell['fleet']));ports=dict(zip(d.SITES,cell['counts']))
        config={'initial_vehicle_parking_ids':ids,'initial_vehicle_counts':counts,'fleet_size':12,'charging_ports_by_station':ports,'active_parking_ids':d.SITES,'charging_queue_policy':'fifo_arrival_tick_vehicle_id','terminal_charging_selection':'minimum_return_time_among_energy_feasible_stations'}
        hashed=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
        homes=[{'vehicle_id':i,'parking_id':s,'node':d.SITES.index(s)+1} for i,s in enumerate(ids,1)]
        vehicles=[{'vehicle_id':str(v['vehicle_id']),'home_depot_id':v['parking_id'],'home_depot_node':str(v['node'])} for v in homes]
        settings={'research_active_depots':d.SITES,'research_initial_vehicle_depots':ids,'research_initial_vehicle_counts':counts,'research_configuration':config,'research_configuration_sha256':hashed,'vehicle_home_depots':homes}
        d.verify_placement(settings,vehicles,cell)
        wrong=copy.deepcopy(vehicles);wrong[0]['home_depot_id']='P16';rejects(lambda:d.verify_placement(settings,wrong,cell))
        wrong=copy.deepcopy(vehicles);wrong[0]['vehicle_id']='12';rejects(lambda:d.verify_placement(settings,wrong,cell))
        bad=copy.deepcopy(settings);bad['research_configuration_sha256']='wrong';rejects(lambda:d.verify_placement(bad,vehicles,cell))
        bad=copy.deepcopy(settings);bad['research_configuration']['charging_ports_by_station']['P02']=99;rejects(lambda:d.verify_placement(bad,vehicles,cell))
    print('PASS metadata negative tests: wrong depot, vehicle ID, fingerprint, ports')

def offline_self_test():
    r.need(r.sha(r.BASE/'archived_app.py')==em.ARCHIVED_SOURCE_SHA,'Archived source changed')
    replay,fresh=d.jobs();r.need((len(replay),len(fresh))==(12,3072),'Schedule size')
    r.need(len({tuple(x.items()) for x in replay+fresh})==3084,'Duplicate job')
    r.need(all(sum(j['index']==i for j in fresh)==24 for i in range(d.N)),'Incomplete seed block')
    r.need(len({d.design_id(c) for c in d.CELLS.values()})==4,'Design ID collision')
    r.need(len(d.verify_prior_seeds([]))==128,'Seed derivation');rejects(lambda:d.verify_prior_seeds([d.seed_candidates()[0]]))
    tree=ast.parse((r.BASE/'archived_app.py').read_text());names={'configure_research_depots','get_depot_allocation','_research_charger_port_mapping'}
    nodes=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name in names];r.need(len(nodes)==3,'Missing actual source functions')
    env={'BENCHMARK_DEPOT':{'candidates':[{'parking_id':s,'node':i} for i,s in enumerate(d.SITES,1)]},'_RESEARCH_DEPOT_CONFIGURATION':None,'RESEARCH_CHARGER_PORT_COUNTS':{},'RESEARCH_CHARGE_START_SOC_FRACTION':.8,'RESEARCH_CHARGE_STOP_SOC_FRACTION':.95,'math':math}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'archived_app.py','exec'),env)
    # Module-like attribute writes must update function globals.
    class Proxy:
        def __getattr__(self,k):return env[k]
        def __setattr__(self,k,v):env[k]=v
    exercise(Proxy());metadata_test()
    from analyze import self_test
    self_test()
    print('PASS offline source-extracted W2 checks; no demand simulation')

def vm_self_test():
    protocol=r.checked();digest=r.sha(r.BASE/'protocol.json')
    with (r.BASE/'execution.lock').open('a') as lock,(r.BASE/'worker.lock').open('a') as worker:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r.need(not list((r.BASE/'receipts').glob('*.json')),'Tests must precede campaign')
        offline_self_test()
        scenario=r.BASE/'nominal';os.chdir(scenario);sys.path.insert(0,str(scenario))
        sim=r.load('w2_vm_test_simulator',scenario/'app.py');em.configure_energy(sim,'E0');sim.initialise_benchmark()
        exercise(sim)
        # Validate the actual settings constructor (no demand generation).
        for cell in d.CELLS.values():
            ids=d.initial_ids(cell);sim.RESEARCH_CHARGER_PORT_COUNTS=dict(zip(d.SITES,cell['counts']));sim.configure_research_depots(d.SITES,ids)
            homes=[{'vehicle_id':i,'parking_id':row['parking_id'],'node':int(row['node'])} for i,row in enumerate(sim.get_depot_allocation(12),1)]
            settings=sim._research_finalize_run_settings({'vehicle_home_depots':homes},'S4')
            vehicles=[{'vehicle_id':str(v['vehicle_id']),'home_depot_id':v['parking_id'],'home_depot_node':str(v['node'])} for v in homes]
            d.verify_placement(settings,vehicles,cell)
        os.chdir(r.BASE);r.checked();r.need(all(not any((r.BASE/s/'results').iterdir()) for s in r.SCENARIOS),'Unexpected raw output')
        test=r.BASE/'vm_test_receipt.json';data={'protocol_sha256':digest,'status':'PASS'}
        if test.exists():r.need(r.read(test)==data,'VM test receipt mismatch')
        else:r.durable(test,data)
        print('VM TEST PASS; protocol SHA256:',digest)
        print('No demand simulations launched. W1 may continue; independent review required.')
