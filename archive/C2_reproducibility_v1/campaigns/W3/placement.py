"""W3 candidate design, archive placement checks and queue-admission audit."""
import hashlib
import json
import math
from collections import Counter

SITES = ['P02', 'P08', 'P16']
SCENARIOS = ['nominal', 'academic', 'hostel']
ALGORITHMS = ['greedy', 'hungarian']
FIFO='fifo_arrival_tick_vehicle_id'
LOW_SOC='lowest_soc_then_arrival_tick_vehicle_id'
CELLS = {
    'A': {'sites': SITES, 'counts': [1,2,3], 'fleet': [4,4,4], 'policy':FIFO},
    'A_balanced': {'sites': SITES, 'counts': [2,2,2], 'fleet': [4,4,4], 'policy':FIFO},
    'A_soc': {'sites': SITES, 'counts': [1,2,3], 'fleet': [4,4,4], 'policy':LOW_SOC},
    'A_balanced_soc': {'sites': SITES, 'counts': [2,2,2], 'fleet': [4,4,4], 'policy':LOW_SOC},
}
CONDITIONS = {'soc25_n150': {'requests': 150, 'soc': .25}}
N = 128
NAMESPACE = 'UGV-STUDY2-W3-QUEUE-POLICY-FACTORIAL-V1'
W1_SHA = '03455c2c009e0892ae1e33113a3c2dd47bdb8d9b3d67b29fe03155c0ea56a1d3'
W2_SHA = 'df591ebef07718f3b28ebe98dbea5b08d8dc6fd225dea18ca7e6d1582c8eb507'
ORIGINAL_ALLOCATOR_SHA='e8e9ed9297d3a1dd79849b0ab0ff226cecf165df99fd744e2200d2fca4bc9237'

def need(ok, message):
    if not ok: raise RuntimeError(message)

def initial_ids(cell):
    need(cell['sites']==SITES and sum(cell['counts'])==6 and sum(cell['fleet'])==12, 'Invalid cell')
    need(all(type(x)==int and x>0 for x in cell['counts']+cell['fleet']), 'Invalid counts')
    return [site for site, n in zip(cell['sites'],cell['fleet']) for _ in range(n)]

def design_id(cell):
    base = '_'.join(cell['sites'])+'__'+'_'.join(map(str,cell['counts']))
    return base if cell['policy']==FIFO else base+'__lowest_soc'

def jobs():
    def job(phase,s,c,a,i):
        return dict(phase=phase,scenario=s,cell=c,algorithm=a,condition='soc25_n150',index=i,model='E0')
    replay=[job('replay',s,c,a,0) for s in SCENARIOS for c in ('A','A_balanced') for a in ALGORITHMS]
    fresh=[job('extension',s,c,a,i) for i in range(N) for s in SCENARIOS for c in CELLS for a in ALGORITHMS]
    return replay,fresh

def seed_candidates():
    return [int.from_bytes(hashlib.sha256(f'{NAMESPACE}|VALIDATION|{i}'.encode()).digest()[:8],'big') & ((1<<63)-1) for i in range(N)]

def verify_prior_seeds(prior):
    seeds=seed_candidates()
    need(len(set(seeds))==N and not set(seeds).intersection(prior),'Seed collision; stop without redraw')
    return seeds

def verify_placement(settings, vehicles, cell):
    expected=initial_ids(cell)
    counts=dict(zip(SITES,cell['fleet']))
    ports=dict(zip(SITES,cell['counts']))
    need(settings['research_active_depots']==SITES,'Wrong active sites')
    need(settings['research_initial_vehicle_depots']==expected,'Wrong ordered initial depot list')
    need(settings['research_initial_vehicle_counts']==counts,'Wrong fleet counts in settings')
    config=settings['research_configuration']
    need(config['initial_vehicle_parking_ids']==expected and config['initial_vehicle_counts']==counts and config['fleet_size']==12,'Wrong configuration fleet')
    need(config['charging_ports_by_station']==ports and config['active_parking_ids']==SITES,'Wrong configuration ports/sites')
    need(config['charging_queue_policy']==cell['policy'] and config['terminal_charging_selection']=='minimum_return_time_among_energy_feasible_stations','Policy changed')
    encoded=json.dumps(config,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('utf-8')
    need(hashlib.sha256(encoded).hexdigest()==settings['research_configuration_sha256'],'Configuration fingerprint mismatch')
    homes=settings['vehicle_home_depots']
    need([(int(v['vehicle_id']),v['parking_id']) for v in homes]==list(enumerate(expected,1)),'Wrong ordered vehicle homes')
    actual=sorted((int(v['vehicle_id']),v['home_depot_id'],int(v['home_depot_node'])) for v in vehicles)
    need(actual==[(i,site,int(homes[i-1]['node'])) for i,site in enumerate(expected,1)],'Wrong actual vehicle homes')
    need(Counter(v[1] for v in actual)==Counter(counts),'Wrong actual fleet counts')
    return {'initial_vehicle_depots':expected,'initial_vehicle_counts':counts,'configuration_sha256':settings['research_configuration_sha256']}

def verify_policy(settings, report, cell, allocator_sha):
    config=settings['research_configuration'];stats=report['charging_queue_statistics'];ports=dict(zip(SITES,cell['counts']))
    need(config['charging_queue_policy']==stats['policy']==cell['policy'],'Policy metadata mismatch')
    need(config['charging_allocator_sha256']==allocator_sha,'Allocator fingerprint mismatch')
    need(config['charging_port_capacity_model']=='finite_ports_nonpreemptive_tick_synchronous_w3_v1','Policy capacity model mismatch')
    need(report['research_charger_ports']==stats['ports_by_station']==ports,'Audit port mismatch')
    need(config['charging_start_soc_fraction']==report['charging_start_soc_fraction']==.8 and config['charging_stop_soc_fraction']==report['charging_stop_soc_fraction']==.95,'Charging thresholds changed')
    grants={s:0 for s in SITES}; waits={s:[] for s in SITES}; times={s:-1. for s in SITES}
    candidates_per_tick={};events=stats['grant_audit'];need(isinstance(events,list),'Missing grant audit')
    for event in events:
        s=event['station'];now=event['now_s'];free=event['free_ports'];retained=event['retained'];c=event['candidates']
        need(s in ports and math.isfinite(now) and now>=0 and now>times[s],'Invalid grant time/station');times[s]=now
        need(type(free)==int and 1<=free<=ports[s] and len(retained)==ports[s]-free and len(set(retained))==len(retained),'Invalid retained ports')
        ids=[x['vehicle_id'] for x in c];all_ids=retained+ids
        need(c and len(set(all_ids))==len(all_ids) and all(type(i)==int and 1<=i<=12 for i in all_ids),'Duplicate/unknown candidate')
        seen=candidates_per_tick.setdefault(now,set());need(not seen.intersection(all_ids),'Vehicle at multiple stations in one grant tick');seen.update(all_ids)
        need(all(math.isfinite(x['soc_Wh']) and 0<=x['soc_Wh']<=9000 and math.isfinite(x['since_s']) and 0<=x['since_s']<=now for x in c),'Invalid candidate SOC/time')
        key=lambda x: ((x['soc_Wh'],) if cell['policy']==LOW_SOC else ())+(x['since_s'],x['vehicle_id'])
        expected=[x['vehicle_id'] for x in sorted(c,key=key)[:free]]
        need(event['granted']==expected,'Grant priority violation')
        grants[s]+=len(expected);waits[s].extend(now-x['since_s'] for x in c if x['vehicle_id'] in expected)
    need(grants==stats['grants_by_station'],'Grant audit count mismatch')
    for s in SITES:need(math.isclose(math.fsum(waits[s]),stats['admitted_wait_seconds'][s],rel_tol=1e-9,abs_tol=1e-5),'Grant audit admitted-wait mismatch')
    return {'policy':cell['policy'],'grant_events':len(events),'grants':grants,'audit_sha256':hashlib.sha256(json.dumps(events,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
