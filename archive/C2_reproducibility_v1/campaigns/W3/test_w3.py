"""W3 allocation parity, priority, and actual step tests; no demand simulation."""
import ast
import copy
import fcntl
import math
import os
import random
import sys
from types import SimpleNamespace as NS
import runner as r
import placement as d
import energy_model as em

def rejects(call):
    try:call()
    except (ValueError,RuntimeError,AssertionError):return
    raise RuntimeError('Invalid input accepted')

def report(allocator,cell,allocator_sha):
    ports=dict(zip(d.SITES,cell['counts']))
    config={'charging_queue_policy':cell['policy'],'charging_allocator_sha256':allocator_sha,'charging_port_capacity_model':'finite_ports_nonpreemptive_tick_synchronous_w3_v1','charging_start_soc_fraction':.8,'charging_stop_soc_fraction':.95}
    return {'research_configuration':config},{'research_charger_ports':ports,'charging_queue_statistics':allocator.statistics(),'charging_start_soc_fraction':.8,'charging_stop_soc_fraction':.95}

def allocator_test(new,old):
    ports=dict(zip(d.SITES,[1,2,3]));rng=random.Random(731123)
    a=old.ChargingPortAllocator(ports);b=new.ChargingPortAllocator(ports,d.FIFO)
    for tick in range(2000):
        requests={i:(rng.choice(d.SITES),rng.random()<.8) for i in range(1,13) if rng.random()<.9}
        soc={i:rng.uniform(1800,8500) for i in requests};now=tick*.3
        r.need(a.allocate(now,.3,requests)==b.allocate(now,.3,requests,soc),'FIFO allocation diverged')
        if tick%100==0 or tick==1999:
            stats=b.statistics();stats.pop('policy');stats.pop('grant_audit');r.need(a.statistics()==stats,'FIFO statistics diverged')
    print('PASS original FIFO parity: 2000 randomized synchronized ticks')
    for mode in (d.FIFO,d.LOW_SOC):
        cell=d.CELLS['A' if mode==d.FIFO else 'A_soc'];b=new.ChargingPortAllocator(ports,mode)
        q={1:('P02',True),2:('P02',True),3:('P02',True),4:('P08',True),5:('P08',True),6:('P08',True)}
        z={1:2200,2:2100,3:2100,4:2200,5:2000,6:2000}
        out=b.allocate(0,1,q,z);chosen=1 if mode==d.FIFO else 2
        r.need(out['occupied']['P02']==(chosen,),'Wrong initial admission')
        r.need(out['occupied']['P08']==((4,5) if mode==d.FIFO else (5,6)),'Wrong independent multiport priority')
        z[3]=1800;out=b.allocate(1,1,q,z);r.need(out['occupied']['P02']==(chosen,),'Preemption occurred')
        q[chosen]=('P02',False);out=b.allocate(2,1,q,z);r.need(out['occupied']['P02']==((2,) if mode==d.FIFO else (3,)),'Wrong next admission')
        before=copy.deepcopy(b.statistics());rejects(lambda:b.allocate(3,1,q,{**z,3:float('nan')}));r.need(before==b.statistics(),'Invalid input mutated state')
        rejects(lambda:b.allocate(3,1,q,{i:v for i,v in z.items() if i!=3}));r.need(before==b.statistics(),'Missing SOC mutated state')
        settings,stats=report(b,cell,'test');d.verify_policy(settings,stats,cell,'test')
        bad=copy.deepcopy(stats);bad['charging_queue_statistics']['grant_audit'][0]['granted']=[12];rejects(lambda:d.verify_policy(settings,bad,cell,'test'))
        bad=copy.deepcopy(stats);bad['charging_queue_statistics']['grants_by_station']['P02']+=1;rejects(lambda:d.verify_policy(settings,bad,cell,'test'))
        print('PASS deterministic priority, ties, capacity, retention, cancellation, audit',mode)
    # Distinct arrival and SOC; equal SOC must honor arrival time, then ID.
    b=new.ChargingPortAllocator(ports,d.LOW_SOC)
    b.allocate(0,1,{4:('P02',True),3:('P02',True)},{4:1800,3:2200})
    b.allocate(1,1,{4:('P02',True),3:('P02',True),1:('P02',True)},{4:1800,3:2100,1:2100})
    out=b.allocate(2,1,{3:('P02',True),1:('P02',True)},{3:2000,1:2000});r.need(out['occupied']['P02']==(3,),'Arrival tiebreak ignored')
    print('PASS equal-SOC arrival-time tiebreak')

def step_test(step,allocator):
    # Actual simulator step function, minimal synthetic fleet; no routes or demand.
    ports={'P02':1};graph=object();movers={i:NS(id=i,node=7,soc_Wh=s,planned_stops=[],passengers_onboard=[],status='idle') for i,s in ((1,2250.),(2,1800.),(3,2000.))}
    b=NS(RUN={'run_id':'unit','vehicle_records':{i:{'energy_consumed_Wh':0.} for i in movers}},G=graph,movers=movers,tick=0,DT_S=.3,SNAPSHOT_EVERY=50,BATTERY_CAPACITY_WH=9000.,_RESEARCH_DEPOT_CONFIGURATION=(('P02',),('P02',)*12),_research_charger_port_mapping=lambda:ports,RESEARCH_CHARGING_QUEUE_POLICY=d.LOW_SOC,RESEARCH_CHARGE_START_SOC_FRACTION=.8,RESEARCH_CHARGE_STOP_SOC_FRACTION=.95,release_due_canonical_requests=lambda:None,expire_waiting_requests=lambda:None,simulation_time_s=lambda:0.)
    e=NS(b=b,run_id='unit',graph=graph,parameters=(),_parameters=lambda:(),_dispatch_due=lambda now:False,research_port_allocator=allocator(ports,d.LOW_SOC),research_port_configuration=ports,research_charge_thresholds=(.8,.95),research_node_to_station={7:'P02'},research_charging_requests={},research_plugged_vehicle_ids=set(),states={i:NS(leg=None) for i in movers},record_velocity=False,advance=lambda m,dt,now:setattr(m,'soc_Wh',m.soc_Wh+1))
    step(e);r.need(e.research_plugged_vehicle_ids=={2} and b.tick==1,'Actual step did not select smallest SOC')
    c=e.research_port_allocator.statistics()['grant_audit'][0]['candidates'];r.need({x['vehicle_id']:x['soc_Wh'] for x in c}=={1:2250.,2:1800.,3:2000.},'Snapshot not taken before motion')
    print('PASS actual step synchronized SOC snapshot before vehicle advance')

def offline_self_test():
    r.need(r.sha(r.BASE/'archived_app.py')==em.ARCHIVED_SOURCE_SHA and r.sha(r.BASE/'original_allocator.py')==d.ORIGINAL_ALLOCATOR_SHA,'Original source hash changed')
    replay,fresh=d.jobs();r.need((len(replay),len(fresh))==(12,3072),'Schedule size');r.need(len({tuple(x.items()) for x in replay+fresh})==3084,'Duplicate jobs')
    r.need(all(sum(j['index']==i for j in fresh)==24 for i in range(d.N)),'Incomplete seed block');r.need(len({d.design_id(c) for c in d.CELLS.values()})==4,'Design identity collision')
    rejects(lambda:d.verify_prior_seeds([d.seed_candidates()[0]]))
    new=r.load('w3_test_allocator',r.BASE/'charging_port_allocator.py');old=r.load('w3_test_original_allocator',r.BASE/'original_allocator.py');allocator_test(new,old)
    tree=ast.parse((r.BASE/'policy_app.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SharedRideEngine');step=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='step');env={'math':math};exec(compile(ast.Module(body=[step],type_ignores=[]),'policy_app.py','exec'),env);step_test(env['step'],new.ChargingPortAllocator)
    from analyze import self_test
    self_test();print('PASS W3 offline checks; no demand simulation')

def vm_self_test():
    protocol=r.checked();digest=r.sha(r.BASE/'protocol.json')
    with (r.BASE/'execution.lock').open('a') as lock,(r.BASE/'worker.lock').open('a') as worker:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(worker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r.need(not list((r.BASE/'receipts').glob('*.json')),'Tests must precede campaign');offline_self_test()
        scenario=r.BASE/'nominal';os.chdir(scenario);sys.path.insert(0,str(scenario));sim=r.load('w3_vm_test_simulator',scenario/'app.py');em.configure_energy(sim,'E0');sim.initialise_benchmark()
        new=r.load('w3_vm_allocator',scenario/'charging_port_allocator.py');step_test(sim.SharedRideEngine.step,new.ChargingPortAllocator)
        for name,cell in d.CELLS.items():
            sim.RESEARCH_CHARGING_QUEUE_POLICY=cell['policy'];ids=d.initial_ids(cell);sim.RESEARCH_CHARGER_PORT_COUNTS=dict(zip(d.SITES,cell['counts']));sim.configure_research_depots(d.SITES,ids)
            homes=[{'vehicle_id':i,'parking_id':row['parking_id'],'node':int(row['node'])} for i,row in enumerate(sim.get_depot_allocation(12),1)]
            settings=sim._research_finalize_run_settings({'vehicle_home_depots':homes},'S4'); vehicles=[{'vehicle_id':str(v['vehicle_id']),'home_depot_id':v['parking_id'],'home_depot_node':str(v['node'])} for v in homes]
            d.verify_placement(settings,vehicles,cell);r.need(settings['research_configuration']['charging_allocator_sha256']==r.sha(scenario/'charging_port_allocator.py'),'Wrong live allocator hash')
            print('PASS live W3 settings',name)
        os.chdir(r.BASE);r.checked();r.need(all(not any((r.BASE/s/'results').iterdir()) for s in r.SCENARIOS),'Unexpected raw output');test=r.BASE/'vm_test_receipt.json';data={'protocol_sha256':digest,'status':'PASS'}
        if test.exists():r.need(r.read(test)==data,'VM test receipt mismatch')
        else:r.durable(test,data)
        print('VM TEST PASS; protocol SHA256:',digest);print('No demand simulations launched; independent review required.')
