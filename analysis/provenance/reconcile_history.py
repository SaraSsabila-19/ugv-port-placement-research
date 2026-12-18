#!/usr/bin/env python3
"""Read-only post-campaign reconciliation, independent of simulator and controller."""
import argparse, collections, csv, hashlib, io, json, os, re, zipfile
from pathlib import Path
from numpy.random import SeedSequence
COLLECTION='1ba969e906ae3445aa5d376b53a086c2f3769194830de39812322ba6e42f0e6a'
RESULTS='330773695017be01b712d35922e28f8b62abda4eedfec22592de0fe98fc1f2d2'
PARTIAL='be334510eb4d713fd53a9dc83693d0c4a7df1fde9299fa7b61ecdbbf6898e3bc'
R20='8b3fb94b9dd9da9de2504e8f8daabe1a5978a20588e2cae473c41d8564efb708'
EXPECTED={'W1':9216,'W2':3072,'W3':3072,'Stress':3840,'W4_confirmatory':3072,'W4_pilot':96,'W5_confirmatory':7248,'W5A_pilot':144,'T1D_confirmatory':1536}
def need(x,msg):
    if not x: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def table(b):return list(csv.DictReader(io.StringIO(b.decode())))
def parse(b):return json.loads(b)
def manifest(b):
    lines=[l.split('  ',1) for l in b.decode().splitlines()];m={n:h for h,n in lines};need(len(m)==len(lines),'Duplicate manifest');return m
def check_zip(z,mname):
    m=manifest(z.read(mname));need(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(m)|{mname},'ZIP coverage');need(all(sha(z.read(n))==h for n,h in m.items()),'ZIP manifest mismatch');return m
def stream(s,i):return sum(int(w)<<(32*k) for k,w in enumerate(SeedSequence([2,s,i]).generate_state(4)))
def seed(stage,net,i):return int.from_bytes(hashlib.sha256(f'W9|{stage}|{net}|{i}'.encode()).digest()[:8],'big')>>1
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--evidence-root',type=Path,default=Path(os.environ.get('W9_EVIDENCE_ROOT','.')))
    for k in ('collection','results','partial','out'):ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--local-root',type=Path,help='Optional relocated historical home-layout root for checking all W4 original receipt files')
    a=ap.parse_args();root=a.evidence_root.resolve();c,r,p,out=[(root/getattr(a,k)).resolve() for k in ('collection','results','partial','out')]
    for path,h in [(c,COLLECTION),(r,RESULTS),(p,PARTIAL)]:need(file_sha(path)==h,'Wrong input: '+str(path))
    need(not out.exists(),'Output exists');rows=[];replays=[];sources={};local_w4=0;extra=[]
    def add(camp,jid,s,h,anchor,level,path=''):
        need(type(s)==int and s>=0 and re.fullmatch(r'[0-9a-f]{64}',h),'Bad identity');rows.append(dict(campaign=camp,execution_id=jid,trial_seed=s,receipt_sha256=h,acceptance_index_sha256=anchor,evidence_level=level,original_path=path))
    with zipfile.ZipFile(c) as z,zipfile.ZipFile(r) as v,zipfile.ZipFile(p) as u:
        cm=check_zip(z,'SHA256SUMS.txt');check_zip(v,'BUNDLE_SHA256SUMS.txt');check_zip(u,'SHA256SUMS.txt');fm=manifest(v.read('frozen_sources/SHA256SUMS.txt'))
        inv=parse(z.read('INVENTORY.json'));by_path={};by_hash={}
        for x in inv:
            need(cm[x['member']]==x['sha256'],'Inventory hash drift');need(x['source'] not in by_path or by_path[x['source']]['sha256']==x['sha256'],'Conflicting source path');by_path[x['source']]=x;by_hash[x['sha256']]=x
        def get(path):return z.read(by_path[path]['member'])
        def gethash(h):return z.read(by_hash[h]['member'])
        old=parse(gethash(fm['evidence/W9_HISTORICAL_NUMERIC_EXCLUSIONS.json']));pool=set(old['values']);need(len(pool)==1355,'Original pool')
        frozen_rows=table(gethash(fm['outputs/HISTORICAL_SEED_RECONCILIATION.csv']));old_report=parse(gethash(fm['outputs/HISTORICAL_SEED_RECONCILIATION.json']));old_by={(x['campaign'],x['execution_id']):x for x in frozen_rows}
        need(len(old_by)==len(frozen_rows),'Frozen duplicate')
        reg=parse(gethash(R20));need(len(reg['receipts'])==19284,'R20 inventory count')
        for camp in ('W1','W2','W3','Stress'):
            rr=[x for x in reg['receipts'] if x[0]==camp];base=rr[0][1].rsplit('/receipts/',1)[0];pb=get(base+'/protocol.json');pr=parse(pb);cb=get(base+'/completion_receipt.json');co=parse(cb);ph=sha(pb);ch=sha(cb)
            need(co['protocol_sha256']==ph and co['completed_runs']==len(rr)==len(pr['jobs'])==len(co['receipt_hashes']),'Historical completion '+camp)
            need(set(co['receipt_hashes'])=={Path(x[1]).name for x in rr},'Receipt index coverage')
            need(len(set(x[1] for x in rr))==len(rr),'Duplicate R20 path')
            for _,path,h,resdir,n in rr:
                b=get(path);d=parse(b);j=d['job'];i=d['job_number'];s=d['record']['trial_seed'];need(sha(b)==h==co['receipt_hashes'][Path(path).name] and d['protocol_sha256']==ph and j==pr['jobs'][i] and i==int(Path(path).stem),'Receipt identity '+path)
                need(d['record']['results_dir']==resdir and len(d['archive_checksums'])==n,'R20 metadata mismatch')
                if j['phase']=='extension':
                    need(s==pr['trial_seeds'][j['index']],'Trial seed mismatch');add(camp,Path(path).stem,s,h,ch,'receipt_bytes_verified',path)
                elif j['phase']=='replay':
                    rp=pr.get('replay_seed_pools',{}).get(j['condition'],pr.get('replay_seeds'));need(s==rp[j['index']],'Replay seed mismatch');replays.append(dict(campaign=camp,execution_id=Path(path).stem,trial_seed=s,receipt_sha256=h,acceptance_index_sha256=ch,original_path=path))
                else:raise ValueError('Unknown phase')
            sources[camp]={'protocol_sha256':ph,'completion_index_sha256':ch,'receipt_count':len(rr)}
        need(len(replays)==84,'Historical replay count')
        # W4: exact release hashes frozen in original W9 record, completion hashes in recovered R20 index.
        for camp,kind,n in [('W4_confirmatory','confirmatory',3072),('W4_pilot','pilot',96)]:
            release_h=old_report['source_fingerprints'][camp];rel=parse(gethash(release_h));candidates={x['sha256'] for x in inv if x['source'].endswith('/'+kind+'_report.json') and 'R20_' in x['source']};need(len(candidates)==1,'W4 report identity');ch=candidates.pop();co=parse(gethash(ch));need(co['release_sha256']==release_h and co[kind+'_jobs']==n==len(rel['jobs']) and set(co['receipt_sha256'])=={j['id'] for j in rel['jobs']},'W4 accepted release mismatch')
            need(co['approval_sha256'] in by_hash,'W4 approval unavailable');approval=parse(gethash(co['approval_sha256']));need(isinstance(approval,dict),'W4 approval type')
            if kind=='confirmatory':
                ep_h={x['sha256'] for x in inv if x['source'].endswith('/w4_job_endpoints.csv')};need(len(ep_h)==1,'W4 endpoint variants');ep=table(gethash(ep_h.pop()));ep={x['job_id']:x for x in ep};need(len(ep)==n,'W4 endpoint coverage')
            for j in rel['jobs']:
                jid=j['id'];s=j['seed'];h=co['receipt_sha256'][jid];need(s==rel['protocol']['seed_pools'][kind][j['seed_index']],'W4 seed pool mismatch');need(int(old_by[camp,jid]['trial_seed'])==s,'W4 frozen seed mismatch')
                if kind=='confirmatory':need(ep[jid]['receipt_sha256']==h and int(ep[jid]['seed'])==s and all(ep[jid][k]==j[k] for k in ('scenario','cell','algorithm')),'W4 endpoint mismatch')
                relative=Path('Downloads')/rel['workspace_name']/'commits'/jid/'controller_receipt.json';level='release_to_complete_receipt_index'
                if a.local_root:
                    f=(a.local_root/relative).resolve();need(f.is_file() and file_sha(f)==h,'W4 local receipt '+str(f));d=parse(f.read_bytes());need(d['job']==j,'W4 local receipt job');local_w4+=1;level='receipt_bytes_verified'
                add(camp,jid,s,h,ch,level,relative.as_posix())
            sources[camp]={'release_sha256':release_h,'completion_index_sha256':ch,'receipt_count':n}
        for x in frozen_rows:
            camp=x['campaign'];jid=x['execution_id'];s=int(x['trial_seed'])
            if camp in ('W5_confirmatory','T1D_confirmatory'):
                add(camp,jid,s,x['receipt_sha256'],old_report['source_fingerprints']['W5 acceptance summary' if camp=='W5_confirmatory' else 'T1D acceptance'],'frozen_accepted_receipt_index_mapping')
            elif camp=='T1D_qualification':extra.append(x)
        pilot=table(u.read('W5A_receipt_seed_mapping.csv'));need(len(pilot)==144,'W5A count')
        for x in pilot:
            jid=x['execution_id'];s=int(x['trial_seed']);need(s==int(old_by['W5A_pilot',jid]['trial_seed']),'W5A seed mismatch');add('W5A_pilot',jid,s,x['receipt_sha256'],x['acceptance_index_sha256'],'previously_verified_receipt_bytes')
        counts=collections.Counter(x['campaign'] for x in rows);need(dict(counts)==EXPECTED and len(rows)==31296,'Historical ledger count');need(len({(x['campaign'],x['execution_id']) for x in rows})==len(rows) and len({x['receipt_sha256'] for x in rows})==len(rows),'Duplicate identity/hash')
        recovered={x['trial_seed'] for x in rows+replays};need(recovered<=pool,'New historical trial seeds found: '+str(sorted(recovered-pool)))
        new=[seed(st,net,i) for st,n in [('TQ',40),('CAL',8),('CONF-A',16),('CONF-C',32)] for net in ['UTP','UM'] for i in range(n)]
        ns={stream(s,i) for s in new for i in range(1,5)};hs={stream(s,i) for s in pool for i in range(1,5)};coll=sorted((set(new)|ns)&(pool|hs));need(len(set(new))==192 and len(ns)==768 and not coll and not set(new)&ns,'Seed collision')
        report={'status':'ACCEPTANCE_INDEX_RECONCILED','collection_manifest_entries':len(cm),'accepted_historical_execution_rows':len(rows),'campaigns':dict(sorted(counts.items())),'replay_receipts_verified_separately':len(replays),'qualification_contract_rows_separate':len(extra),'unique_mapped_trial_seeds':len({x['trial_seed'] for x in rows}),'historical_numeric_exclusion_count':len(pool),'historical_trial_or_replay_seeds_new_to_pool':0,'historical_derived_stream_count':len(hs),'new_trial_count':len(new),'new_stream_count':len(ns),'collisions':coll,'receipt_evidence_levels':dict(collections.Counter(x['evidence_level'] for x in rows)),'W4_local_receipts_verified':local_w4,'source_indexes':sources,'new_simulations':0,'frozen_files_modified':0,'limitations':['Acceptance-index reconciliation is not a fresh raw archive audit. W4 receipt bytes are only verified if local-root is supplied. W5/T1D use frozen accepted index mappings; W5A uses earlier authenticated receipt mapping.','The historical numeric pool includes earlier exclusions; absence of collisions is relative to available trial values and the documented v2 derived-stream rule, not proof about every unrecorded earlier RNG state.','The 31,296 ledger excludes 84 original replay receipts and 96 T1D qualification contract rows; those are tracked separately.']}
    out.mkdir(parents=True)
    for name,data in [('historical_execution_seed_ledger.csv',rows),('historical_replays.csv',replays),('t1d_qualification_contract_only.csv',extra)]:
        with (out/name).open('x',newline='') as f:w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    (out/'HISTORICAL_RECONCILIATION.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps(report,indent=2,sort_keys=True))
if __name__=='__main__':main()
