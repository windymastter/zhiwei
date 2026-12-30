"""Encode local, fixed splits once without altering any existing checkpoint."""
import argparse, hashlib, json, time
from pathlib import Path
import numpy as np
from run import ROOT, records
from fusion_model import encoder, style, FEATURES
from detect_trained import EXPERIMENT
from benchmark import load_run

CACHE = ROOT/'data/fusion-cache'
def rows_for(name, split):
    if name in ('ai','ai_extra','rumor'):
        return records(name,split)
    path=ROOT/'data/fusion'/name/(split+'.jsonl')
    return [json.loads(s) for s in path.read_text(encoding='utf8').splitlines()]

def digest(rows):
    h=hashlib.sha256()
    for row in rows:
        h.update(json.dumps([row['text'][:256],row['label']],ensure_ascii=False).encode())
    return h.hexdigest()

def encode(name, split, batch):
    task='ai' if name.startswith('ai') else 'rumor'
    rows=rows_for(name,split)
    dst=CACHE/f'{name}-{split}.npz'
    CACHE.mkdir(exist_ok=True)
    fingerprint=digest(rows)
    if dst.exists():
        with np.load(dst) as data:
            if str(data['digest'])==fingerprint and list(data['features'])==list(FEATURES):
                print('reused',dst.name,flush=True)
                return
    start=time.perf_counter()
    fn=encoder(task)
    _,cnn=load_run(EXPERIMENT/f'{task}-textcnn-42')
    n=len(rows)
    x=np.zeros((n,768),np.float32)
    z=np.zeros((n,2),np.float32)
    texts=[r['text'][:256] for r in rows]
    idx=sorted(range(n),key=lambda i:len(texts[i]))
    for i in range(0,n,batch):
        at=idx[i:i+batch]
        inputs=[texts[j] for j in at]
        z[at,0],x[at]=fn(inputs)
        z[at,1]=cnn(inputs)
        if i%(batch*100)==0:
            print(name,split,i,n,round(time.perf_counter()-start,1),flush=True)
    s=np.asarray([style(t) for t in texts],np.float32)
    assert all(np.isfinite(m).all() for m in (x,z,s))
    temp=dst.with_suffix('.part.npz')
    np.savez(temp,digest=fingerprint,features=FEATURES,x=x,z=z,s=s,y=[r['label'] for r in rows])
    temp.replace(dst)
    print('encoded',dst.name,n,round(time.perf_counter()-start,1),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('datasets',nargs='+')
    parser.add_argument('--batch',type=int,default=32)
    args=parser.parse_args()
    for name in args.datasets:
        splits=['train','val','test']
        if name=='rumor': splits+=['external_news']
        for split in splits: encode(name,split,args.batch)
