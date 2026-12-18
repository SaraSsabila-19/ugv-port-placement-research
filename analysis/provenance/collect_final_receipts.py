#!/usr/bin/env python3
"""Recover the last original W4 receipts and earlier seed source files, read-only."""
import argparse, csv, hashlib, json, os, zipfile
from pathlib import Path
from datetime import datetime
R20='8b3fb94b9dd9da9de2504e8f8daabe1a5978a20588e2cae473c41d8564efb708'
COLLECTION='1ba969e906ae3445aa5d376b53a086c2f3769194830de39812322ba6e42f0e6a'
W4=[('confirmatory','d1a1deadfb9cde512ec2e2b8e0b8059dfd45928f17649c07c5426f70ee4915ca','88075231605d027cd136d6f6d101d06827619fcc2da888e0fa11c8f6f12a333a',3072),('pilot','a7e34a786dbe0ee534cc0d071322d1b42f0440adb1be0acadd6c85ebf38c257d','21986c89b870d871b3552ebd43ed724d86047db2798ea8921af3abdfa701eea1',96)]
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(ok,m):
    if not ok:raise ValueError(m)
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--evidence-root',type=Path,default=Path(os.environ.get('W9_EVIDENCE_ROOT',str(Path.home()))));ap.add_argument('--collection',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    root=a.evidence_root.resolve();need(digest(a.collection)==COLLECTION,'Collection identity');out=a.out;need(not out.exists(),'Output exists')
    report={'w4_receipts_verified':{},'earlier_seed_source_files_verified':0,'issues':[],'new_simulations':0,'frozen_files_modified':0};payload={}
    with zipfile.ZipFile(a.collection) as z:
        inv=json.loads(z.read('INVENTORY.json'));by_hash={x['sha256']:x['member'] for x in inv};by_path={x['source']:x for x in inv}
        def get(h):b=z.read(by_hash[h]);need(sha(b)==h,'Member identity');return json.loads(b)
        reg=get(R20);protected={x[0]:x[1] for x in reg['protected']};paths=set()
        for camp in ('W1','W2','W3','Stress'):
            q=next(q for q in reg['receipts'] if q[0]==camp);p=q[1].rsplit('/receipts/',1)[0]+'/protocol.json';paths.update(get(by_path[p]['sha256'])['earlier_seed_sources_checked'])
        need(len(paths)==20 and paths<=protected.keys(),'Early source coverage');old_home=Path('/home/sara')
        for old in sorted(paths):
            relative=Path(old).relative_to(old_home);p=root/relative;h=protected[old]
            if p.is_file() and not p.is_symlink():b=p.read_bytes()
            elif h in by_hash:b=z.read(by_hash[h])
            else:report['issues'].append({'missing_earlier_source':relative.as_posix()});continue
            if sha(b)!=h:report['issues'].append({'earlier_source_hash_mismatch':relative.as_posix()});continue
            payload['earlier_sources/'+relative.as_posix()]=b;report['earlier_seed_source_files_verified']+=1
        for kind,rel_h,idx_h,n in W4:
            rel=get(rel_h);idx=get(idx_h);need(idx['release_sha256']==rel_h and len(rel['jobs'])==n==len(idx['receipt_sha256']),'W4 release/index identity');count=0
            for j in rel['jobs']:
                jid=j['id'];p=root/'Downloads'/rel['workspace_name']/'commits'/jid/'controller_receipt.json';h=idx['receipt_sha256'][jid]
                if not p.is_file() or p.is_symlink():report['issues'].append({'missing_w4_receipt':str(p.relative_to(root))});continue
                b=p.read_bytes()
                if sha(b)!=h or json.loads(b)['job']!=j:report['issues'].append({'w4_receipt_identity_mismatch':str(p.relative_to(root))});continue
                payload[f'W4/{kind}/{jid}.json']=b;count+=1
            report['w4_receipts_verified'][kind]=count
    report['status']='FINAL_SOURCE_RECOVERY_PASS' if report['earlier_seed_source_files_verified']==20 and sum(report['w4_receipts_verified'].values())==3168 and not report['issues'] else 'FINAL_SOURCE_RECOVERY_INCOMPLETE'
    payload['REPORT.json']=(json.dumps(report,indent=2,sort_keys=True)+'\n').encode();manifest={n:sha(b) for n,b in payload.items()}
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):z.writestr(n,b)
        z.writestr('SHA256SUMS.txt',''.join(f'{h}  {n}\n' for n,h in sorted(manifest.items())))
    with zipfile.ZipFile(out) as z:need(z.testzip() is None and all(sha(z.read(n))==h for n,h in manifest.items()),'Output integrity')
    print(json.dumps({**report,'issues':report['issues'][:10],'total_issues':len(report['issues'])},indent=2));print('ZIP:',out);print('SHA256:',digest(out))
if __name__=='__main__':main()
