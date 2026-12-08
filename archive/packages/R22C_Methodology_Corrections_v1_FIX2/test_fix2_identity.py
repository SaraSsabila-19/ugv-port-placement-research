"""Identity schema tests only; synthetic rows are not experimental evidence."""
import csv,copy,json
from pathlib import Path
from export_utp import runtime_identity,extract,ROLES
ROOT=Path(__file__).resolve().parent
with (ROOT/'evidence/partial_w2_identity_excerpt.csv').open(newline='') as f: actual=list(csv.DictReader(f))
x=actual[0]; rec=dict(run_id=x['run_id'],trial_seed=int(x['trial_seed']),trial_index=int(x['trial_index']),algorithm=x['algorithm'],scenario_id='academic',completed_requests=112,unserved_requests=38)
assert len(actual)==66
for x in actual: runtime_identity(x,rec,'Partial recovery identity')
# Build complete synthetic fixtures with the real identity schema.
q=[];w=[];look={(role,1):100.0 for role in ROLES}
for i in range(1,151):
    t=i*10;lost=i>112
    q.append(dict(actual[0],request_id=str(i),created_time_s=str(t),request_completed='0' if lost else '1',failure_reason='pickup_deadline_exceeded' if lost else '',assigned_time_s='' if lost else str(t),pickup_time_s='' if lost else str(t+10)))
    w.append(dict(request_id=str(i),arrival_time_s=str(t),max_wait_s='480',pickup_node='1'))
for scenario in ('nominal','academic','hostel'):
    rec['scenario_id']=scenario; c,r=extract(q,w,rec,look);assert c['direct_feasible']==150 and c['direct_feasible_unserved']==38
neg=[]
for field,wrong in [('scenario','academic'),('scenario','S3'),('run_id','bad'),('trial_seed','0'),('trial_index','1'),('algorithm','hungarian')]:
    bad=copy.deepcopy(q);bad[0][field]=wrong
    try:extract(bad,w,rec,look)
    except RuntimeError as e: assert 'identity '+field in str(e);neg.append(field+':'+wrong)
    else:raise AssertionError('Accepted wrong identity '+field)
print(json.dumps(dict(actual_partial_identity_rows=66,synthetic_full_positive_cases=3,synthetic_identity_negative_cases=neg),indent=2))
