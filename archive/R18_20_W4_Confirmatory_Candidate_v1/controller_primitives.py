"""Durable receipt and regular-file hashing primitives retained from R18.15."""
import hashlib,json,os
from pathlib import Path

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def read(p):return json.loads(p.read_bytes())

def fsdir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def write(p,d):
    with p.open('xb') as f:f.write(canonical(d)+b'\n');f.flush();os.fsync(f.fileno())
    fsdir(p.parent)

def files(p,exclude=()):
    require(p.is_dir() and not p.is_symlink(),'Invalid directory')
    result={}
    for f in sorted(p.rglob('*')):
        require(not f.is_symlink() and (f.is_dir() or f.is_file()),'Nonregular member')
        rel=f.relative_to(p).as_posix()
        if f.is_file() and rel not in exclude:result[rel]=sha(f)
    return result
