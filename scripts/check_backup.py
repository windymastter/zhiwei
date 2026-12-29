"""Validate every file of the first GPU run against the server's SHA-256 manifest."""
import hashlib
from pathlib import Path

root=Path(__file__).resolve().parents[1]/'experiments/first-gpu'
def check():
    lines=(root/'reports/runs.sha256').read_text(encoding='utf8').splitlines()
    failed=[]
    for line in lines:
        digest,rel=line.split('  ',1)
        path=root/rel
        if not path.is_file():
            failed.append('pending '+rel)
            continue
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=digest:
                failed.append('failed '+rel)
    print('Verified',len(lines)-len(failed),'of',len(lines))
    for msg in failed:
        print(msg)
    if failed or not lines:
        raise SystemExit(1)
if __name__=='__main__':
    check()
