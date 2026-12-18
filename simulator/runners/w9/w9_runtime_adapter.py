"""Candidate runtime override and passive observer. No engine import or execution.
Must be invoked only by a future authenticated worker before engine initialisation.
"""
import json,math,hashlib
from pathlib import Path
from w9_design import need
MODELS={'E0':0.012,'ESOGU':0.02823}
EPS=1e-6

def configure_energy(sim,parameter_path,expected_sha,model):
    raw=Path(parameter_path).read_bytes();need(hashlib.sha256(raw).hexdigest()==expected_sha,'Parameter fingerprint')
    p=json.loads(raw);need(p=={'model':model,'effective_c_rr':MODELS[model]},'Unregistered parameter override')
    need(float(sim.UGV_C_RR)==0.012,'Nominal base must be configured first')
    # Keep the catalogue nominal; apply only AFTER nominal benchmark initialization
    # and BEFORE any runtime engine/reset. One fresh process per job.
    need(sim.BENCHMARK_DEPOT is not None and sim._SHARED_RIDE_ENGINE is None,"Override stage")
    need(not any(sim.RUN.get(k,False) for k in ("headless_running","batch_running","experiment_started")),"Active simulation")
    sim.UGV_C_RR=p['effective_c_rr']
    sim.clear_path_cache()
    need(sim.UGV_C_RR==MODELS[model],'Override failed')

class PlanObserver:
    def __init__(self,sim):self.sim=sim;self.by_vehicle={}
    def __call__(self,vehicle,source,stations,service,reserve,legs,choice):
        """Records actual calls, never evaluates extra routes or chooses a station."""
        v=self.by_vehicle.setdefault(str(vehicle.id),dict(calls=0,incomplete_station_coverage=0,no_route_candidates=0,none_with_route=0,energy_infeasible_candidates=0,charging_dependent_candidates=0,max_initial_need_Wh=0.0,min_actual_slack_Wh=None,min_no_charge_slack_Wh=None,selected_requirement_mismatch=0,service_only_rejections=0,max_selected_initial_need_Wh=0.0))
        v['calls']+=1
        ledger=self.sim.RUN['vehicle_records'][vehicle.id];withdraw=float(ledger['energy_consumed_Wh']);charged=float(ledger['energy_charged_Wh']);soc=float(vehicle.soc_Wh)
        need(all(math.isfinite(x) and x>=0 for x in (withdraw,charged,soc,service,reserve)),'Invalid diagnostic')
        expected={int(x['node']) for x in stations}
        # The authentic selector returns before invoking any leg predictor when
        # the remaining service plus reserve is already infeasible.
        if soc + 1e-9 < reserve + service:
            need(not legs and choice is None,'Selector early-return contract')
            v['service_only_rejections']+=1
            v['none_with_route']+=int(source in expected)
            v['energy_infeasible_candidates']+=1
            v['max_initial_need_Wh']=max(v['max_initial_need_Wh'],withdraw+service)
            return
        actual={t for u,t,e in legs if u==source}
        energies={t:e for u,t,e in legs if u==source and e is not None}
        # The authentic policy represents a station at the current node as
        # zero travel time/energy without calling leg_predictor.
        if source in expected:actual.add(source);energies[source]=0.0
        if expected!=actual:v['incomplete_station_coverage']+=1
        if not energies:v['no_route_candidates']+=1
        if choice is None and energies:v['none_with_route']+=1
        for e in energies.values():
            need(math.isfinite(e) and e>=0,'Invalid return energy')
            req=service+e+reserve;slack=soc-req;nocharge=slack-charged
            v['max_initial_need_Wh']=max(v['max_initial_need_Wh'],withdraw+service+e)
            for k,x in [('min_actual_slack_Wh',slack),('min_no_charge_slack_Wh',nocharge)]:
                v[k]=x if v[k] is None else min(v[k],x)
            v['energy_infeasible_candidates']+=int(slack < -1e-9)
            v['charging_dependent_candidates']+=int(nocharge < -EPS)
        if choice is not None:
            v['max_selected_initial_need_Wh']=max(v['max_selected_initial_need_Wh'],withdraw+service+float(choice.travel_energy_Wh))
            expected_req=service+float(choice.travel_energy_Wh)+reserve
            v['selected_requirement_mismatch']+=int(abs(float(choice.required_total_Wh)-expected_req)>EPS)
    def snapshot(self):return json.loads(json.dumps(self.by_vehicle,allow_nan=False))
