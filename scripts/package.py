"""Build separate platform archives and generate a SHA-256 inventory."""
import json
import zipfile
from pathlib import Path
from verify import ROOT,sha,verify

PACK=ROOT/'packages'
PACK.mkdir(exist_ok=True)

def files(folder):
    return sorted(p for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix!='.part')

def build(name,items,prefix='text-detection'):
    dst=PACK/(name+'.zip')
    tmp=dst.with_suffix('.zip.part')
    with zipfile.ZipFile(tmp,'w',allowZip64=True) as z:
        for item in items:
            p=ROOT/item
            rel=p.relative_to(ROOT).as_posix()
            if rel.startswith('.work/wheels/'):
                rel='wheels/'+p.name
            method=zipfile.ZIP_STORED if p.suffix in ('.bin','.safetensors','.whl') else zipfile.ZIP_DEFLATED
            z.write(p,prefix+'/'+rel,compress_type=method)
    with zipfile.ZipFile(tmp) as z:
        bad=z.testzip()
        if bad:
            raise ValueError(bad)
    tmp.replace(dst)
    print(dst.name,dst.stat().st_size,flush=True)
    return sha(dst)+'  '+dst.name+'\n'

def main():
    assets={p.relative_to(ROOT).as_posix():sha(p) for p in files('data/ready')+files('models')}
    (ROOT/'reports/assets.json').write_text(json.dumps(assets,indent=2),encoding='utf8')
    verify()
    core=['README.md','requirements.txt','start.ipynb','scripts/run.py','scripts/verify.py','reports/assets.json',
          'reports/data.json','SOURCES.md']
    core+=files('models/chinese-roberta-wwm-ext')+files('data/ready/ai')+files('data/ready/rumor')
    hashes=build('01-core',core)
    for name,path in [('02-ai-extra','data/ready/ai_extra'),('03-qwen-05b','models/Qwen2.5-0.5B'),
                      ('04-qwen-15b','models/Qwen2.5-1.5B'),('05-english','data/ready/english'),
                      ('06-linux-py311-wheels','.work/wheels')]:
        items=files(path)
        if items:
            hashes+=build(name,items)
    (PACK/'SHA256SUMS.txt').write_text(hashes,encoding='ascii')
if __name__=='__main__':
    main()
