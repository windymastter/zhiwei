"""Post-training holdout check on normalized text and actual token IDs."""
import json
import numpy as np
from transformers import AutoTokenizer
from run import ROOT
from train_fusion import OUT, metrics, data
from encode_fusion import rows_for
from prepare import key
from detect_trained import EXPERIMENT

def keys(tok,name,split):
    rows=rows_for(name,split)
    for i in range(0,len(rows),512):
        texts=[r['text'][:256] for r in rows[i:i+512]]
        ids=tok(texts,max_length=256,truncation=True)['input_ids']
        for t,x in zip(texts,ids):
            yield key(t),tuple(x)

def main():
    tok=AutoTokenizer.from_pretrained(ROOT/'models/chinese-roberta-wwm-ext',local_files_only=True)
    for task in ('ai','rumor'):
        folder=OUT/task
        cfg=json.loads((folder/'config.json').read_text())
        basecut=json.loads((EXPERIMENT/cfg['base']/'decision.json').read_text())['threshold']
        known=set()
        for dataset in cfg['datasets']:
            for split in ('train','val'):
                for pair in keys(tok,dataset,split):known.update(pair)
        reports={}
        tests=[(d,'test') for d in cfg['datasets']]
        if task=='rumor': tests.append(('rumor','external_news'))
        for name,split in tests:
            label=split if name==task else name
            seen=set()
            keep=[]
            for i,pair in enumerate(keys(tok,name,split)):
                if any(p in known or p in seen for p in pair):continue
                seen.update(pair)
                keep.append(i)
            with np.load(folder/(label+'.npz')) as p:
                assert np.array_equal(data(name,split)[-1],p['y'])
                y=p['y'][keep]
                result={k:metrics(y,p[col][keep]>cut) for k,col,cut in [
                    ('original','base',basecut),('gate','gate',cfg['gate_cutoff']),
                    ('weighted','scores',cfg['cutoff'])]}
                reports[label]=result
                print(task,label,len(keep),[round(100*r['macro avg']['f1-score'],3) for r in result.values()])
        (folder/'audit.json').write_text(json.dumps(reports,indent=2))
if __name__=='__main__': main()
