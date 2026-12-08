"""W2 fixed candidate design and archive-level placement checks."""
import hashlib
import json
from collections import Counter

SITES = ['P02', 'P08', 'P16']
SCENARIOS = ['nominal', 'academic', 'hostel']
ALGORITHMS = ['greedy', 'hungarian']
CELLS = {
    'A': {'sites': SITES, 'counts': [1,2,3], 'fleet': [4,4,4]},
    'A_balanced': {'sites': SITES, 'counts': [2,2,2], 'fleet': [4,4,4]},
    'A_proportional': {'sites': SITES, 'counts': [1,2,3], 'fleet': [2,4,6]},
    'A_balanced_unequal_fleet': {'sites': SITES, 'counts': [2,2,2], 'fleet': [2,4,6]},
}
CONDITIONS = {'soc25_n150': {'requests': 150, 'soc': .25}}
N = 128
NAMESPACE = 'UGV-STUDY2-W2-PLACEMENT-FACTORIAL-V1'
W1_SHA = '03455c2c009e0892ae1e33113a3c2dd47bdb8d9b3d67b29fe03155c0ea56a1d3'

def need(ok, message):
    if not ok: raise RuntimeError(message)

def initial_ids(cell):
    need(cell['sites']==SITES and sum(cell['counts'])==6 and sum(cell['fleet'])==12, 'Invalid cell')
    need(all(type(x)==int and x>0 for x in cell['counts']+cell['fleet']), 'Invalid counts')
    return [site for site, n in zip(cell['sites'],cell['fleet']) for _ in range(n)]

def design_id(cell):
    base = '_'.join(cell['sites'])+'__'+'_'.join(map(str,cell['counts']))
    return base if cell['fleet']==[4,4,4] else base+'__fleet_'+'_'.join(map(str,cell['fleet']))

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
    need(config['charging_queue_policy']=='fifo_arrival_tick_vehicle_id' and config['terminal_charging_selection']=='minimum_return_time_among_energy_feasible_stations','Policy changed')
    encoded=json.dumps(config,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('utf-8')
    need(hashlib.sha256(encoded).hexdigest()==settings['research_configuration_sha256'],'Configuration fingerprint mismatch')
    homes=settings['vehicle_home_depots']
    need([(int(v['vehicle_id']),v['parking_id']) for v in homes]==list(enumerate(expected,1)),'Wrong ordered vehicle homes')
    actual=sorted((int(v['vehicle_id']),v['home_depot_id'],int(v['home_depot_node'])) for v in vehicles)
    need(actual==[(i,site,int(homes[i-1]['node'])) for i,site in enumerate(expected,1)],'Wrong actual vehicle homes')
    need(Counter(v[1] for v in actual)==Counter(counts),'Wrong actual fleet counts')
    return {'initial_vehicle_depots':expected,'initial_vehicle_counts':counts,'configuration_sha256':settings['research_configuration_sha256']}
