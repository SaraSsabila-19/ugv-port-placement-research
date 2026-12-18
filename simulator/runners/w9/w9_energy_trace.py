"""TQ-only passive trace of completed legs and independent force/energy arithmetic.
No engine import, no route queries in observer, no extra simulator steps.
"""
import math,csv,io
from w9_design import need
LIMIT=8

def identity(v,start,end,distance,pred):
    return (int(v),int(start),int(end),float(distance),float(pred))

class Trace:
    def __init__(self):self.pending={};self.samples=[]
    def start(self,vehicle,leg):
        if len(self.samples)>=LIMIT or leg is None or leg.distance<=0:return
        k=identity(vehicle,leg.nodes[0],leg.nodes[-1],leg.distance,leg.energy)
        self.pending[k]={'nodes':[int(n) for n in leg.nodes],'mass_kg':float(leg.mass),'distance_m':float(leg.distance),'duration_s':float(leg.duration),'energy_Wh':float(leg.energy),'phases':[{name:float(getattr(x,name)) for name in ('duration','speed','acceleration','force','distance','final_speed')} for x in leg.phases]}
    def finished(self,events):
        for e in events:
            if len(self.samples)>=LIMIT:break
            k=identity(e['vehicle_id'],e['start_node'],e['end_node'],e['distance_m'],e['predicted_driving_energy_Wh'])
            if e['distance_m']<=0:continue
            need(k in self.pending,'Completed leg lacks passive trace')
            self.samples.append({'event':dict(e),'leg':self.pending[k]})
        if len(self.samples)>=LIMIT:self.pending.clear()

def verify(samples,params,graph,ledger):
    """Recompute from actual node sequence and flat-road motion forces, not engine helpers.
    graph is an independent directed graph with minimum length per ordered edge.
    ledger is the authenticated completed-leg CSV rows.
    """
    need(params['UGV_C_RR']==.02823,'ESOGU coefficient missing from settings')
    need(0<=len(samples)<=LIMIT,'Trace sample count');matches=0;max_error=0.
    events={ (int(r['vehicle_id']),int(r['start_node']),int(r['end_node']),float(r['start_time_s']),float(r['end_time_s'])):r for r in ledger }
    used=set()
    for s in samples:
        e=s['event'];leg=s['leg'];nodes=leg['nodes'];key=(int(e['vehicle_id']),int(e['start_node']),int(e['end_node']),float(e['start_time_s']),float(e['end_time_s']))
        need(key in events and key not in used,'Trace/ledger identity mismatch');used.add(key);r=events[key]
        need(nodes[0]==key[1] and nodes[-1]==key[2] and len(nodes)>=2,'Trace path mismatch')
        need(all(graph.has_edge(u,v) for u,v in zip(nodes,nodes[1:])),'Trace wrong-way edge')
        distance=math.fsum(float(graph[u][v]['length']) for u,v in zip(nodes,nodes[1:]))
        need(abs(distance-leg['distance_m'])<=1e-6 and abs(distance-float(r['distance_m']))<=1e-6,'Trace path distance mismatch')
        phases=leg['phases'];need(bool(phases) and leg['mass_kg']>0,'Empty motion phases');mass=leg['mass_kg'];energies=[];previous=0.
        for ph in phases:
            need(all(math.isfinite(x) for x in ph.values()) and ph['duration']>0 and ph['distance']>0,'Invalid motion trace')
            need(abs(ph['speed']-previous)<=1e-6,'Phase speed discontinuity');previous=ph['final_speed']
            need(abs(ph['speed']+ph['acceleration']*ph['duration']-ph['final_speed'])<=1e-6 and abs(.5*(ph['speed']+ph['final_speed'])*ph['duration']-ph['distance'])<=1e-6,'Phase kinematic inconsistency')
            resistance=mass*params['UGV_G']*params['UGV_C_RR']+.5*params['UGV_RHO']*params['UGV_C_D']*params['UGV_A']*ph['speed']**2
            force=resistance+params['UGV_ROTATIONAL_MASS_FACTOR']*mass*ph['acceleration']
            need(abs(force-ph['force'])<=1e-6,'ESOGU phase force mismatch')
            energies.append(max(0.,force)*ph['distance']/(params['UGV_ETA']*3600.)+params['UGV_DRIVING_AUX_POWER_W']*ph['duration']/3600.)
        need(abs(previous)<=1e-6 and abs(math.fsum(x['distance'] for x in phases)-distance)<=1e-6 and abs(math.fsum(x['duration'] for x in phases)-leg['duration_s'])<=1e-6,'Motion phase ledger mismatch')
        energy=math.fsum(energies);err=max(abs(energy-leg['energy_Wh']),abs(energy-float(r['predicted_driving_energy_Wh'])),abs(energy-float(r['executed_driving_energy_Wh'])))
        need(err<=1e-6,'ESOGU driving-energy mismatch');max_error=max(max_error,err);matches+=1
    return {'samples':matches,'max_abs_energy_error_Wh':max_error,'tolerance_Wh':1e-6,'scope':'sampled completed legs, phase-level energy and directed path; not target-vehicle validation'}
