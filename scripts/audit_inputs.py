"""Stress-test on distinct inputs as seen by the two default deployment models."""
from pathlib import Path
import hashlib, json, re, unicodedata
import os
os.environ.update(HF_HUB_OFFLINE='1',USE_TF='0',RAYON_NUM_THREADS='4')
from transformers import AutoTokenizer
from sklearn.metrics import classification_report,confusion_matrix

root=Path(__file__).resolve().parents[1]
out=root/'experiments/first-gpu'
if not out.exists():out=root
tok=AutoTokenizer.from_pretrained(root/'models/chinese-roberta-wwm-ext',local_files_only=True)
def keys(task,split):
    p=root/'data/ready'/task/(split+'.jsonl')
    rows=[json.loads(line) for line in p.read_text(encoding='utf8').splitlines()]
    texts=[r['text'][:256] for r in rows]
    ids=tok(texts,max_length=256,truncation=True)['input_ids']
    return [(r['id'],re.sub(r'[\W_]','',unicodedata.normalize('NFKC',t).lower()),tuple(i))
            for r,t,i in zip(rows,texts,ids)]
result={}
for name,tasks,tests in [
    ('ai-mixed-42',['ai','ai_extra'],[('ai','test','test'),('ai_extra','test','extra_test')]),
    ('rumor-roberta-42',['rumor'],[('rumor','test','test'),('rumor','external_news','external_news')])]:
    folder=out/'runs'/name
    threshold=json.loads((folder/'decision.json').read_text())['threshold']
    seen_text,seen_ids=set(),set()
    for task in tasks:
        for split in ['train','val']:
            for _,t,i in keys(task,split):
                seen_text.add(t)
                seen_ids.add(i)
    for task,split,report in tests:
        pred={r['id']:r for r in json.loads((folder/(report+'-predictions.json')).read_text())}
        y,yp=[],[]
        removed={'seen':0,'within_test':0}
        texts,inputs=set(),set()
        for idx,t,i in keys(task,split):
            if t in seen_text or i in seen_ids:
                removed['seen']+=1
                continue
            if t in texts or i in inputs:
                removed['within_test']+=1
                continue
            texts.add(t)
            inputs.add(i)
            y.append(pred[idx]['label'])
            yp.append(int(pred[idx]['margin']>threshold))
        metrics=classification_report(y,yp,labels=[0,1],output_dict=True,zero_division=0)
        metrics.update(removed=removed,confusion=confusion_matrix(y,yp).tolist())
        result[name+'/'+report]=metrics
        print(name,report,len(y),removed,metrics['macro avg']['f1-score'],metrics['confusion'])
(out/'input-audit.json').write_text(json.dumps(result,indent=2),encoding='utf8')
