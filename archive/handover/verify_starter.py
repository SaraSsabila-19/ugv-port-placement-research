from pathlib import Path
from hashlib import sha256
root = Path(__file__).resolve().parent
rows = (root / 'SHA256SUMS.txt').read_text().splitlines()
for row in rows:
    expected, name = row.split('  ', 1)
    path = root / name
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit('FAIL: ' + name)
print(f'PASS: {len(rows)} compact handover fingerprints')
