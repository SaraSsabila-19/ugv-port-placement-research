#!/usr/bin/env python3
"""Post-campaign, read-only reproduction. No engine or worker execution.
Explicit inputs can be located anywhere. Only a new output directory is written.
"""
import argparse, hashlib, json, os, subprocess, sys, zipfile
from pathlib import Path, PurePosixPath
BUNDLE='330773695017be01b712d35922e28f8b62abda4eedfec22592de0fe98fc1f2d2'
HANDOFF='3da42dd9d47a69c75fe4dbde1f30094bc290ee4f8b014a584d8d0bc6bfb930aa'
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def need(x,m):
    if not x: raise RuntimeError(m)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--evidence-root',type=Path,default=Path(os.environ.get('W9_EVIDENCE_ROOT','.')))
    for k in ('bundle','handoff','export','out'): a.add_argument('--'+k,type=Path,required=True)
    v=a.parse_args(); root=v.evidence_root.resolve(); resolve=lambda x:(root/x).resolve()
    bundle,handoff,export,out=map(resolve,(v.bundle,v.handoff,v.export,v.out))
    need(digest(bundle)==BUNDLE,'Verified result bundle identity');need(digest(handoff)==HANDOFF,'STEP06 identity');need(export.is_file(),'STEP07 input missing');need(not out.exists(),'Output directory already exists')
    out.mkdir(parents=True); work=out/'recomputed';work.mkdir()
    with zipfile.ZipFile(bundle) as z:
        manifest={}
        for line in z.read('BUNDLE_SHA256SUMS.txt').decode().splitlines():
            h,n=line.split('  ',1);p=PurePosixPath(n);need(n not in manifest and not p.is_absolute() and '..' not in p.parts,'Unsafe manifest');manifest[n]=h
        need(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(manifest)|{'BUNDLE_SHA256SUMS.txt'},'Manifest coverage')
        for n,h in manifest.items():
            b=z.read(n);need(hashlib.sha256(b).hexdigest()==h,'Member identity '+n)
            if n.startswith(('frozen_sources/','step06_metadata/')) or n in ('independent_recompute.py',):
                p=work/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        text=z.read('audit_and_analyze.py').decode(); expected={k:json.loads(z.read(k)) for k in ('A.json','C.json','audit.json')}
    # Only the non-frozen STEP07 driver is adapted. All numerical code is unchanged.
    old1="export=root.parent/'W9_STEP07_ANALYSIS_INPUTS_20261215_161950 (Copy).zip'"
    old2="prior=root.parent/'W9_STEP06_CONF_REVIEW_HANDOFF.zip'"
    need(text.count(old1)==text.count(old2)==1,'Unexpected original driver')
    text=text.replace(old1,'export=Path(sys.argv[1]).resolve()').replace(old2,'prior=Path(sys.argv[2]).resolve()')
    driver=work/'audit_and_analyze_portable.py';driver.write_text(text)
    subprocess.run([sys.executable,'-I','-B',str(driver),str(export),str(handoff)],check=True)
    diffs=[];ncomp=0;maxdiff=0.
    def compare(x,y,path):
        nonlocal ncomp,maxdiff
        if isinstance(x,dict):
            need(isinstance(y,dict) and set(x)==set(y),'Key mismatch '+path)
            for k in x:compare(x[k],y[k],path+'/'+k)
        elif isinstance(x,list):
            need(isinstance(y,list) and len(x)==len(y),'List mismatch '+path)
            for i,(a,b) in enumerate(zip(x,y)):compare(a,b,path+'/'+str(i))
        elif type(x) in (int,float) and type(y) in (int,float):
            d=abs(x-y);ncomp+=1;maxdiff=max(maxdiff,d)
            if d>1e-9:diffs.append([path,x,y])
        else:need(x==y,'Classification mismatch '+path)
    for n,x in expected.items():compare(x,json.loads((work/n).read_text()),n)
    subprocess.run([sys.executable,'-I','-B',str(work/'independent_recompute.py')],check=True)
    # Differences must be examined, never silently accepted as a reproduction pass.
    report={'status':'PORTABLE_ANALYSIS_PASS' if not diffs else 'NUMERIC_DIFFERENCES_REVIEW_REQUIRED','comparison_count':ncomp,'max_absolute_numeric_difference':maxdiff,'numeric_differences':diffs,'input_sha256':{'bundle':digest(bundle),'handoff':digest(handoff),'export':digest(export)},'output_sha256':{n:digest(work/n) for n in ('A.json','C.json','audit.json','endpoints.csv','independent_recompute.json')},'new_simulations':0,'frozen_sources_modified':0,'scope':'Post-campaign analysis portability; no live simulation or relocated historical startup test.'}
    (out/'PORTABILITY_REPORT.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));need(not diffs,'Numeric differences require review')
if __name__=='__main__':main()
