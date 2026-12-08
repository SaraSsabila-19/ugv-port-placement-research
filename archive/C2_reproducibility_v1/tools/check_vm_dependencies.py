#!/usr/bin/env python3
"""Read-only check of missing protected dependencies on the original VM. No simulation or writes."""
import csv,hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with (root/'evidence/VM_missing_protected_files.csv').open(newline='') as f:
 rows=list(csv.DictReader(f))
counts={'match':0,'missing':0,'mismatch':0,'unreadable':0}
for r in rows:
 p=Path(r['original_absolute_path'])
 try:
  if not p.is_file(): status='missing'
  else:
   with p.open('rb') as q:
    h=hashlib.sha256()
    for b in iter(lambda:q.read(1024*1024),b''):h.update(b)
   status='match' if h.hexdigest()==r['expected_sha256'] else 'mismatch'
 except OSError: status='unreadable'
 counts[status]+=1
 print(json.dumps({'path':str(p),'status':status}))
print(json.dumps({'totals':counts}))
raise SystemExit(0 if counts['match']==len(rows) else 1)
