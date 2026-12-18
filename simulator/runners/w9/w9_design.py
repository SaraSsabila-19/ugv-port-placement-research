"""Offline draft registry, SOC grid and workload binding. Never imports engine."""
import hashlib, json, itertools, math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
NETS=('UTP','UM'); MODELS=('E0','ESOGU'); SCENARIOS=('nominal','academic','hostel')
ROLES={'UTP':['P02','P08','P16'],'UM':['UM:P05','UM:P02','UM:P01']} # UM role IDs must be checked against local release
FLEETS={'Fplus':[2,4,6],'Fminus':[6,4,2]}
PORTS={6:[3,2,1],7:[4,2,1],8:[4,3,1],9:[5,3,1],10:[5,3,2],11:[5,4,2],12:[6,4,2]}
def need(ok,msg):
    if not ok: raise ValueError(msg)
def seed(stage,net,i):
    return int.from_bytes(hashlib.sha256(f'W9|{stage}|{net}|{i}'.encode()).digest()[:8],'big')>>1
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def round_soc(x):
    need(math.isfinite(x),'Nonfinite SOC')
    return int((Decimal(str(x))*200).quantize(Decimal('1'),rounding=ROUND_HALF_UP))*5 # per-mille

def grids(bands):
    """Inputs: {E0:[L,U],ESOGU:[L,U]} per network. Return per-mille points and prediction labels."""
    need(set(bands)==set(MODELS),'Missing band')
    out={}
    for m,(l,u) in bands.items():
        need(.2<l<u<1,'Invalid band')
        points=[max(210,round_soc(l-.025)),round_soc(l),round_soc((l+u)/2),round_soc(u+.025)]
        need(all(210<=p<=1000 for p in points),'Grid outside valid SOC; stop before test')
        need(points[0]/1000<l and points[-1]/1000>u,'Boundary points lost after rounding; stop')
        out[m]={'g1':points[0],'g2':points[1],'g3':points[2],'g4':points[3]}
    d=round_soc((bands['E0'][1]+bands['ESOGU'][0])/2)
    need(210<=d<=1000,'No valid discrimination point')
    strong=bands['E0'][1]<d/1000<bands['ESOGU'][0]
    for m in MODELS:out[m]['sD']=d
    return {'points':out,'strong':strong,'sD':d}

def cell(f,allocation,P=6):
    need(f in FLEETS and allocation in ('aligned','opposed') and P in PORTS,'Invalid cell')
    p=PORTS[P].copy()
    if (f=='Fminus')==(allocation=='opposed'):p.reverse()
    # F+ opposed p descending, F- aligned p descending
    if allocation=='aligned':need(P==6,'Aligned reference restricted to six ports')
    return FLEETS[f].copy(),p

def job(stage,net,i,sc,f,a,P,s,m,category):
    fv,pv=cell(f,a,P);sd=seed(stage,net,i)
    return dict(stage=stage,network=net,seed_index=i,seed=sd,scenario=sc,algorithm='greedy',routing='directed',requests=150,arrival_window_s=1800,max_sim_s=14400,policy='baseline_time',roles=ROLES[net],fleet_id=f,fleet=fv,allocation=a,ports=pv,total_ports=P,soc_milli=s,model=m,category=category,workload_group=f'W9|{stage}|{net}|{i}|{sc}|150',execution_authorised=False)
def identify(rows):
    for i,r in enumerate(rows):r['job_id']=f"W9-{r['stage']}-{i:05d}"
    need(len({r['job_id'] for r in rows})==len(rows),'Duplicate job IDs');return rows

def calibration():
    return identify([job('CAL',n,i,sc,f,a,6,600,m,'CAL') for n,m,i,sc,f,a in itertools.product(NETS,MODELS,range(8),SCENARIOS,FLEETS,('aligned','opposed'))])
def charger():
    return identify([job('CONF-C',n,i,sc,f,a,p,250,'E0','REF' if a=='aligned' else 'TEST') for n,i,sc,f in itertools.product(NETS,range(32),SCENARIOS,FLEETS) for a,p in [('aligned',6)]+[('opposed',p) for p in PORTS]])
def threshold(pred):
    need(set(pred)==set(NETS),'Prediction network coverage')
    return identify([job('CONF-A',n,i,sc,f,a,6,s,m,'TEST') for n,m,i,sc,f,a in itertools.product(NETS,MODELS,range(16),SCENARIOS,FLEETS,('aligned','opposed')) for s in sorted(set(pred[n]['points'][m].values()))])
def technical(utp_refs,um_refs):
    need(len(utp_refs)==len(um_refs)==12,'Replay count')
    r=[]
    for net,refs in zip(NETS,(utp_refs,um_refs)):
      for i,ref in enumerate(refs):
        for mode in ('absent','nominal_observed'):
          r.append(dict(stage='TQ',network=net,category='TQ_REPLAY',reference=ref,slot=i,override_mode=mode,execution_authorised=False))
    for n in NETS:
      cells=[]
      for si,sc in enumerate(SCENARIOS):
        f=tuple(FLEETS)[si%2];cells.append((sc,'E0',f,'aligned',6,250))
        for p in PORTS:cells.append((sc,'E0',tuple(FLEETS)[(p+si)%2],'opposed',p,250))
        for m in MODELS:
          for s in (210,600):cells.append((sc,m,f,'aligned' if s==600 else 'opposed',6,s))
      for i,(sc,m) in enumerate(itertools.product(SCENARIOS,MODELS)):
        if i in (0,1,4,5):cells.append((sc,m,tuple(FLEETS)[i%2],'opposed',6,1000))
      need(len(cells)==40,'TQ coverage budget')
      for k,(sc,m,f,a,p,s) in enumerate(cells):r.append(job('TQ',n,k,sc,f,a,p,s,m,'TQ_COVERAGE'))
    return identify(r)

def validate_tq_coverage(rows):
    fresh=[r for r in rows if r['category']=='TQ_COVERAGE'];need(len(fresh)==80 and len(rows)==128,'TQ count')
    need({(r['network'],r['model'],r['scenario']) for r in fresh}==set(itertools.product(NETS,MODELS,SCENARIOS)),'Model/scenario coverage')
    need({(r['network'],r['scenario'],r['total_ports']) for r in fresh if r['model']=='E0' and r['soc_milli']==250}==set(itertools.product(NETS,SCENARIOS,PORTS)),'Capacity/scenario coverage')
    need({(r['network'],r['model'],r['scenario'],r['soc_milli']) for r in fresh if r['soc_milli'] in (210,600)}==set(itertools.product(NETS,MODELS,SCENARIOS,(210,600))),'Low/calibration SOC coverage')
    for n,sc,mode in itertools.product(NETS,SCENARIOS,('absent','nominal_observed')):
      need(any(r['network']==n and r['category']=='TQ_REPLAY' and r['reference']['job']['scenario']==sc and r['override_mode']==mode for r in rows),'Replay mode coverage')
    return True
def audit_rows(rows):
    groups={}; sd={}; ids=set()
    for r in rows:
      need(r['job_id'] not in ids,'Duplicate ID');ids.add(r['job_id']);need(r['execution_authorised'] is False,'Unexpected authorisation')
      if 'workload_group' not in r:continue
      need(sum(r['fleet'])==12 and sum(r['ports'])==r['total_ports'] and min(r['ports'])>=1,'Allocation invalid')
      need(r['routing']=='directed' and 210<=r['soc_milli']<=1000,'Operating point invalid')
      key=(r['stage'],r['network'],r['seed_index']);need(sd.setdefault(key,r['seed'])==r['seed'],'Seed drift')
      ident=(r['network'],r['seed'],r['scenario'],r['requests']);need(groups.setdefault(r['workload_group'],ident)==ident,'Workload identity mismatch')
    need(len(set(sd.values()))==len(sd),'Seed collision')
    return groups

def bind_workloads(rows,manifest,root):
    """Hash and identity check of canonical workload bytes; generator/semantic validator still required."""
    groups=audit_rows(rows);root=Path(root).resolve();need(set(manifest)==set(groups),'Manifest coverage')
    for k,(net,sd,sc,req) in groups.items():
        x=manifest[k];p=(root/x['file']).resolve();need(p.is_relative_to(root) and p.is_file(),'Unsafe workload path')
        need((x['network'],x['seed'],x['scenario'],x['requests'])==(net,sd,sc,req),'Manifest identity mismatch')
        need(sha(p)==x['canonical_sha256'],'Workload hash mismatch')
    return [{**r,'canonical_sha256':manifest[r['workload_group']]['canonical_sha256']} for r in rows if 'workload_group' in r]
