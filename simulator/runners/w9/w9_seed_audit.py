"""Trial and named-stream audit. Actual runtime derivation copied from authenticated AST."""
from numpy.random import SeedSequence
from w9_design import seed,NETS,need
import json,csv,sys
from pathlib import Path
STREAMS={'demand':1,'arrival':2,'algorithm':3,'initial_soc':4}
def derive(s,stream):
    need(type(s) is int and s>=0,'Invalid seed')
    return sum(int(w)<<(32*i) for i,w in enumerate(SeedSequence([2,s,STREAMS[stream]]).generate_state(4)))
def audit(old_trials,recorded_streams=()):
    old=set(old_trials);old_streams={derive(s,k) for s in old for k in STREAMS}|set(recorded_streams)
    new=[seed(stage,n,i) for stage,size in [('TQ',40),('CAL',8),('CONF-A',16),('CONF-C',32)] for n in NETS for i in range(size)]
    streams=[derive(s,k) for s in new for k in STREAMS]
    need(len(set(new))==len(new) and len(set(streams))==len(streams),'W9 internal collision')
    collisions=sorted((set(new)|set(streams))&(old|old_streams));internal=sorted(set(new)&set(streams))
    return dict(new_trial_count=len(new),new_stream_count=len(streams),historical_trial_count=len(old),historical_derived_or_recorded_stream_count=len(old_streams),collisions=collisions,internal_trial_stream_collisions=internal,pass_available_only=not collisions and not internal)
if __name__=='__main__':
    import ast
    p=Path(sys.argv[1]);e=json.loads((p/'partial_seed_evidence.json').read_text());trials=e['w5a_reported_seeds']+e['qualification_trial_seeds']+[int(r['seed']) for r in csv.DictReader((p/'T1D_seeds_DRAFT.csv').open())]
    trials+=e['historical_replay_trial_seeds']+json.loads((p/'engine_default_trial_seeds.json').read_text())['engine_default_TRIAL_SEEDS']
    # Isolated pure-function extraction; do not import the simulator.
    tree=ast.parse((p.parent/'code/backend_source_w9_candidate.py').read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='derive_trial_seed');ns={'SEED_DERIVATION_VERSION':2,'SEED_STREAM_IDS':STREAMS};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<pure seed function>','exec'),ns);new=[seed(stage,n,i) for stage,size in [('TQ',40),('CAL',8),('CONF-A',16),('CONF-C',32)] for n in NETS for i in range(size)];checks=sum(derive(s,k)==ns['derive_trial_seed'](s,k) for s in new for k in STREAMS);need(checks==768,'Engine derivation mismatch')
    out=audit(trials);out['pure_engine_derivation_checks']=checks;out['limitation']='Partial numeric lists only; original historical sources and stream derivations not fully available. Freeze prohibited.';print(json.dumps(out,indent=2))
