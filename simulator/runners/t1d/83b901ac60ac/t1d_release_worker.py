
import collections
import resource
import time
from pathlib import Path
import w5_main_integration_check as i
from w5_main_integration_check import w,v,h,q,need,validate,MAX_SIM,POLICY,DESIGN



def check_file(path, expected):
    path = Path(path)
    need(path.is_file(), "Missing source: " + str(path))
    need(w.sha(path) == expected, "Source drift: " + str(path))
    return path

def check_static_inputs(a, binding):
    j = binding["job"]
    s = j["scenario"]

    need(
        j["network"] == "UTP"
        and j["policy"] == "baseline_time"
        and j["requests"] == 150
        and j["model"] == "E0"
        and j["soc"] == 0.25,
        "Unregistered scientific operating point"
    )

    need(
        binding["routing"] in ("undirected", "directed"),
        "Invalid routing condition"
    )

    need(
        binding["engine_sha256"] in a.engine_hashes,
        "Unregistered engine"
    )

    check_file(binding["engine"], binding["engine_sha256"])

    check_file(
        a.w2 / "protocol.json",
        a.w2_protocol_sha256
    )

    protocol = w.read(a.w2 / "protocol.json")

    for name in (
        "app.py",
        "utp_graph.graphml",
        "hotspot_locations.csv",
        "flexible_depot_policy.py",
        "charging_port_allocator.py"
    ):
        rel = s + "/" + name

        check_file(
            a.w2 / rel,
            protocol["fingerprints"][rel]
        )

    check_file(
        a.w2 / "energy_model.py",
        protocol["fingerprints"]["energy_model.py"]
    )

    need(
        w.sha(a.w2 / s / "utp_graph.graphml")
        == binding["graph_sha256"],
        "Graph binding mismatch"
    )

    return protocol

def prepare(a, c, binding, out):
    import os
    import sys
    import shutil
    import logging

    j = binding["job"]
    s = j["scenario"]

    protocol = check_static_inputs(a, binding)

    need(
        os.environ.get("V2_ROUTING_MODE") == binding["routing"],
        "Process routing mode mismatch"
    )

    need(not out.exists(), "Runtime must be fresh")

    out.mkdir()
    work = out / s
    work.mkdir()

    logging.disable(logging.INFO)

    sys.path.insert(0, str(a.candidate))
    import production_worker as backend

    sys.path.insert(0, str(a.w2))
    import runner
    import energy_model as em

    need(
        runner.checked(full=False) == protocol,
        "Frozen W2 runner mismatch"
    )

    raw = (a.w2 / s / "app.py").read_bytes()

    need(w.digest(raw) == w.RAW, "Original raw engine mismatch")

    shutil.copyfile(binding["engine"], work / "app.py")

    for name in (
        "flexible_depot_policy.py",
        "charging_port_allocator.py",
        "utp_graph.graphml",
        "hotspot_locations.csv"
    ):
        shutil.copyfile(
            a.w2 / s / name, work / name
        )

    need(
        w.sha(work / "app.py") == binding["engine_sha256"],
        "Copied runtime engine mismatch"
    )

    os.chdir(work)
    sys.path.insert(0, str(work))

    sim = runner.load("t1d_release_runtime", work / "app.py")

    em.configure_energy(sim, "E0")
    sim.initialise_benchmark()

    need(
        backend.verify_guards(sim, raw) == 7,
        "Runtime execution guards"
    )

    need(
        not sim.G.is_directed()
        and len(sim.G) == 474,
        "Frozen catalogue graph changed"
    )

    if hasattr(sim, "ROUTING_G"):
        need(
            sim.ROUTING_MODE == binding["routing"]
            and sim.ROUTING_G.is_directed()
                == (binding["routing"] == "directed"),
            "Routing graph mode mismatch"
        )

        need(
            sim.routing_record()["graph_sha256"]
            == binding["graph_sha256"],
            "Routing graph fingerprint mismatch"
        )
    else:
        need(
            binding["routing"] == "undirected"
            and binding["phase"] == "frozen_engine_identity",
            "Frozen engine assigned to wrong condition"
        )

    roles = j["roles"]

    homes = [
        role
        for role, count in zip(roles, j["fleet"])
        for _ in range(count)
    ]

    ports = dict(zip(roles, j["ports"]))

    need(
        len(homes) == 12 and sum(ports.values()) == 6,
        "Fleet-port allocation"
    )

    sim.TRIAL_SEEDS = [j["seed"]]
    sim.CURRENT_SCENARIO = "S4"
    sim.DEPOT_LAYOUT = "three"
    sim.THREE_DEPOT_IDS = tuple(roles)
    sim.THREE_DEPOT_PROVENANCE = (
        "W5 release-bound allocation; registered seed index "
        "recorded in network_validation"
    )

    sim.EXPERIMENT_CONFIG["S4"] = {
        **sim.EXPERIMENT_CONFIG["S4"],
        "requests": j["requests"],
        "initial_soc_range": [j["soc"]] * 2
    }

    sim.RESEARCH_CHARGER_PORT_COUNTS = ports.copy()
    sim.configure_research_depots(roles, homes)
    sim._make_run_id = lambda: j["id"]

    need(
        sim._research_charger_port_mapping() == ports
        and [
            x["parking_id"]
            for x in sim.get_depot_allocation(12)
        ] == homes,
        "Prepared allocation drift"
    )

    need(
        sim.ARRIVAL_WINDOW_S == 1800
        and sim.MAX_WAIT_S == 480
        and sim.EXPERIMENT_CONFIG["S4"]["vehicles"] == 12,
        "Operating point changed"
    )

    return None, sim, raw, backend, work, homes, ports

class DirectionGuard:
    """B6 guard activated only after canonical preparation."""

    def __init__(self, sim, routing):
        self.sim = sim
        self.routing = routing
        self.saved = {}
        self.calls = 0
        self.rejections = 0

    def enable(self):
        if self.routing != "directed":
            return

        need(not self.saved, "Duplicate B6 activation")

        for name in (
            "shortest_path",
            "single_source_dijkstra",
            "single_source_dijkstra_path_length"
        ):
            original = getattr(self.sim.nx, name)
            self.saved[name] = original

            def guarded(*args, _original=original, **kwargs):
                graph = args[0] if args else kwargs.get("G")

                if graph is self.sim.G:
                    self.rejections += 1
                    raise RuntimeError(
                        "B6: operational routing on catalogue graph"
                    )

                self.calls += 1
                return _original(*args, **kwargs)

            setattr(self.sim.nx, name, guarded)

    def restore(self):
        for name, fn in self.saved.items():
            setattr(self.sim.nx, name, fn)
        self.saved.clear()

    def record(self):
        return {
            "routing": self.routing,
            "routing_calls_checked": self.calls,
            "catalogue_routing_rejections": self.rejections,
            "guard_restored": not self.saved
        }

def route_evidence(a, sim, binding, folder):
    if hasattr(sim, "routing_record"):
        record = sim.routing_record()

        need(
            record["routing_mode"] == binding["routing"]
            and record["graph_sha256"] == binding["graph_sha256"],
            "Runtime routing identity"
        )

        if binding["routing"] == "directed":
            for event in record["no_directed_path_events"]:
                need(
                    not (
                        event["source"] in sim._ROUTING_MAIN_COMPONENT
                        and event["target"] in sim._ROUTING_MAIN_COMPONENT
                    ),
                    "Main-component missing-path event"
                )

    else:
        record = {
            "routing_mode": "undirected",
            "graph_sha256": binding["graph_sha256"],
            "routing_graph_is_module_graph": True,
            "no_directed_path_events": []
        }

    auditor = a.auditor.DirectionAuditor.from_graphml(
        a.w2 / binding["job"]["scenario"] / "utp_graph.graphml",
        binding["graph_sha256"]
    )

    direction, frequencies = auditor.audit_leg_csv(
        (folder / "leg_execution_events.csv").read_bytes(),
        binding["job"]["id"],
        binding["routing"]
    )

    return record, direction

def prepare_payload(a,c,history,binding,out,identity):
    j=binding['job'];need(identity['job']==j,'Job identity')
    w.GUARDED=binding['engine_sha256']
    v.GUARDED=binding['engine_sha256']
    t=time.monotonic();pf,sim,raw,backend,work,homes,ports=prepare(a,c,binding,out)
    sim.THREE_DEPOT_PROVENANCE="W5 release-bound allocation; registered seed index recorded in network_validation"
    from flexible_depot_policy import select_feasible_station
    unit=q.self_test(select_feasible_station)
    def generate():
        od,records=sim.prepare_canonical_trial(j['requests'],demand_seed=sim.derive_trial_seed(j['seed'],'demand'),arrival_seed=sim.derive_trial_seed(j['seed'],'arrival'))
        need(len(od)==len(records)==len(set(od))==j['requests'],'Canonical count')
        need([x.request_id for x in records]==list(range(1,j['requests']+1)) and all((x.pickup_node,x.dropoff_node)==pair and x.pickup_node!=x.dropoff_node and 0<=x.arrival_time_s<=1800 and x.max_wait_s==480 and sim.nx.has_path(sim.G,*pair) for x,pair in zip(records,od)),'Canonical rows')
        return w.encode_trial(sim,records)
    canonical=generate();need(canonical==generate(),'Canonical reproducibility');digest=w.digest(canonical);path=out/'canonical_expected.csv';path.write_bytes(canonical)
    ident=identity
    need(digest==binding['canonical_sha256']==ident['canonical_sha256'] and canonical==Path(binding['canonical_workload']).read_bytes(),'Release-bound workload mismatch')
    old_settings=sim.build_run_settings
    def settings(*args,**kw):
        s=old_settings(*args,**kw);s['network_validation']=ident;return s
    sim.build_run_settings=settings
    def payload(run_id,fleet,trial,*,run_settings):return dict(run_id=run_id,fleet=[dict(vehicle_id=m.id,node=m.node,home_depot_node=m.home_depot_node,home_depot_id=m.home_depot_id,soc_Wh=float(m.soc_Wh)) for _,m in sorted(fleet.items())],canonical=w.encode_trial(sim,trial),settings=h.normalized(run_settings))
    ns=dict(vars(sim));ns['prepare_run_output_files']=payload;exec(w.reset_prefix(raw),ns,ns)
    expected=ns['reset_run_state'](j['algorithm'],seed=j['seed'],scenario='S4',trial_index=0)
    w.check_payload(expected,{'job':{**j,'seed_index':0},'canonical_sha256':digest,'canonical_workload':binding['canonical_workload']},homes,ports,sim,ident)
    w.write(out/'prepared_job.json',{k:x for k,x in expected.items() if k!='canonical'})
    return {
        "j":j, "t":t, "sim":sim, "raw":raw,
        "backend":backend, "work":work, "homes":homes,
        "ports":ports, "ident":ident, "expected":expected,
        "payload":payload, "old_settings":old_settings,
        "unit":unit, "select_feasible_station":select_feasible_station
    }


def worker(a,c,history,binding,out,identity):
    a.authorise_child(binding, out, identity)

    ctx=prepare_payload(a,c,history,binding,out,identity)
    j=ctx["j"]
    t=ctx["t"]
    sim=ctx["sim"]
    raw=ctx["raw"]
    backend=ctx["backend"]
    work=ctx["work"]
    homes=ctx["homes"]
    ports=ctx["ports"]
    ident=ctx["ident"]
    expected=ctx["expected"]
    payload=ctx["payload"]
    old_settings=ctx["old_settings"]
    unit=ctx["unit"]
    select_feasible_station=ctx["select_feasible_station"]
    funcs=backend.original_functions(raw);methods=backend.extract_methods(raw)
    need(set(funcs)=={'run_headless','reset_to_trial','reset_run_state','prepare_run_output_files'} and set(methods)=={'advance','dispatch','step'},'Guard definitions')
    saved={k:getattr(sim,k) for k in funcs};saved_methods={k:getattr(sim.SharedRideEngine,k) for k in methods};original=sim.SharedRideEngine._research_select_station
    counters=collections.Counter(calls=0,changed=0,feasible=0,none=0);calls=0
    def queue_adapter(self,vehicle,final_node,remaining_service_energy_Wh,return_mass_kg,*,objective='time'):
        need(self.research_port_allocator is not None,'Missing allocator')
        snap=self.research_port_allocator.statistics();stations=[{'parking_id':str(row['parking_id']),'node':int(row['node'])} for row in self.b._v2_active_depots()]
        baseline=original(self,vehicle,final_node,remaining_service_energy_Wh,return_mass_kg,objective=objective)
        result=q.select_queue_pressure(baseline_selector=select_feasible_station,allocator_snapshot=snap,vehicle_id=vehicle.id,source_node=int(final_node),active_stations=stations,soc_Wh=float(vehicle.soc_Wh),reserve_Wh=float(self.b.BATTERY_CAPACITY_WH)*float(self.b.BATTERY_RESERVE_FRACTION),service_energy_Wh=remaining_service_energy_Wh,leg_predictor=lambda u,v:self._leg(u,v,return_mass_kg),objective=objective)
        need((baseline is None)==(result is None),'Policy changed feasible-set existence');counters['calls']+=1
        need(snap==self.research_port_allocator.statistics(),'Selector mutated allocator')
        if result is None:counters['none']+=1
        else:
            counters['feasible']+=1;counters['changed']+=int(result.parking_id!=baseline.parking_id)
        return result
    direction_guard=DirectionGuard(sim,binding["routing"])
    cpu_started=time.process_time()
    try:
        compiled={}
        for k,code in funcs.items():
            local={};exec(code,vars(sim),local);compiled[k]=local[k]
        def output(run_id,fleet,trial,*,run_settings):
            nonlocal calls
            need(calls==0 and payload(run_id,fleet,trial,run_settings=run_settings)==expected,'Live reset mismatch');calls+=1
            output_result=compiled['prepare_run_output_files'](run_id,fleet,trial,run_settings=run_settings)
            direction_guard.enable()
            return output_result
        sim.prepare_run_output_files=output
        for k in ('reset_run_state','reset_to_trial'):setattr(sim,k,compiled[k])
        for k,code in methods.items():
            local={};exec(code,vars(sim),local);setattr(sim.SharedRideEngine,k,local[k])
        if j['policy']=='queue_pressure_draft':sim.SharedRideEngine._research_select_station=queue_adapter
        else:need(sim.SharedRideEngine._research_select_station is original,'Baseline changed')
        need(sim.run_headless is saved['run_headless'],'Public guard changed')
        status=compiled['run_headless']('S4',j['algorithm'],0,max_sim_s=MAX_SIM,flush_every=200,record_velocity=False)
        folder=work/'results'/j['id'];need(calls==1 and status['status']=='completed' and Path(status['results_dir']).resolve()==folder.resolve(),'Incomplete technical run')
        record=validate(history,out,folder,j,expected,ident,sim=sim);need(record==validate(history,out,folder,j,expected,ident),'Live/disk disagreement')
        # Zero feasible selector calls are a valid outcome, never a reason to drop a seed.
    finally:
        direction_guard.restore()
        for k,f in saved.items():setattr(sim,k,f)
        for k,f in saved_methods.items():setattr(sim.SharedRideEngine,k,f)
        sim.SharedRideEngine._research_select_station=original;sim.build_run_settings=old_settings
    need(backend.verify_guards(sim,raw)==7,'Guard restoration');check_static_inputs(a,binding)
    report={'status':'W5_RELEASE_ARCHIVE_PASS','job':j,'validation':record,'archive_manifest':v.manifest(folder),'selector_counts':dict(counters),'policy_unit_tests':unit,'wall_s':time.monotonic()-t,'peak_rss_KiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'confirmatory_execution_authorised':ident['confirmatory_authorised']}
    routing_record,direction_audit=route_evidence(a,sim,binding,folder)
    report.update({
        "routing_record":routing_record,
        "direction_audit":direction_audit,
        "B6_guard":direction_guard.record(),
        "worker_cpu_s":time.process_time()-cpu_started
    })
    need(report["B6_guard"]["catalogue_routing_rejections"]==0,
         "Operational catalogue-routing rejection")
    w.write(out/'technical_report.json',report)
