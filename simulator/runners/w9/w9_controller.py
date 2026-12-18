"""Hard-disabled draft controller. This version cannot launch any simulator."""
import argparse,json,hashlib
from pathlib import Path

def verify_manifest(root):
    root=Path(root).resolve();count=0;seen=set()
    for line in (root/'SHA256SUMS.txt').read_text().splitlines():
        h,n=line.split('  ',1);p=(root/n).resolve()
        if n in seen or not p.is_relative_to(root) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise RuntimeError('Manifest failure: '+n)
        seen.add(n);count+=1
    return count

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['verify','technical','calibration','production']);p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));a=p.parse_args()
    if a.mode!='verify':raise SystemExit('EXECUTION BLOCKED: no freeze, approved release, qualified worker, or stage approvals exist. No engine import.')
    print(json.dumps({'status':'DRAFT_OFFLINE_ONLY','manifest_entries':verify_manifest(a.root),'simulations_executed':0,'execution_authorised':False}))
if __name__=='__main__':main()
