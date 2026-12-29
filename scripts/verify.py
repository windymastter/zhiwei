"""Integrity, split and model checks. Does not fit models."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT=Path(__file__).resolve().parents[1]

def sha(file):
    with file.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(2**20),b''):
            h.update(block)
    return h.hexdigest()

def verify():
    manifest=json.loads((ROOT/'reports/assets.json').read_text(encoding='utf8'))
    stats=json.loads((ROOT/'reports/data.json').read_text(encoding='utf8'))['sets']
    for rel,digest in manifest.items():
        f=ROOT/rel
        if not f.exists() and not (ROOT/Path(rel).parts[0]/Path(rel).parts[1]).exists():
            continue
        if not f.exists() and rel.startswith('data/ready/') and not f.parent.exists():
            continue
        if not f.is_file() or sha(f)!=digest:
            raise ValueError(f'文件缺失或校验失败 {rel}')
    if not (ROOT/'models/chinese-roberta-wwm-ext/pytorch_model.bin').is_file():
        raise FileNotFoundError('缺少中文 RoBERTa 权重')
    seen=set()
    for task in ('ai','rumor','ai_extra'):
        folder=ROOT/'data/ready'/task
        if task=='ai_extra' and not folder.exists():
            continue
        groups=set()
        for split in ['train','val','test']+(['external_news'] if task=='rumor' else []):
            name=task+'/'+split
            current=set()
            counts={'0':0,'1':0}
            with (folder/(split+'.jsonl')).open(encoding='utf8') as f:
                for line in f:
                    r=json.loads(line)
                    k=re.sub(r'[\W_]','',unicodedata.normalize('NFKC',r['text']).lower())
                    if not k or k in seen or r['split']!=split or r['task']!=task.split('_')[0]:
                        raise ValueError(name+' 重复、空文本或划分错误 '+r['id'])
                    seen.add(k)
                    current.add(r['group_id'])
                    counts[str(r['label'])]+=1
            if groups & current or counts!=stats[name]['labels'] or not min(counts.values()):
                raise ValueError('分组交叉或标签计数异常 '+name)
            groups.update(current)
            print(name,counts)
    print('OK: checksums, labels, distinct texts and split groups')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--models',action='store_true')
    a=p.parse_args()
    verify()
    if a.models:
        import gc,sys
        import run
        for m in ['svm','textcnn','roberta','fusion',*run.QWEN]:
            if m in run.QWEN and not (ROOT/'models'/run.QWEN[m]).exists():
                continue
            sys.argv=['run.py','--model',m,'--task','rumor' if m in ['roberta','textcnn'] else 'ai']
            run.main()
            gc.collect()
            run.torch.cuda.empty_cache()
        if (ROOT/'models/chatgpt-detector-roberta-chinese').is_dir():
            from demo import detect
            print('Demo:',detect('窗外的雨停了，我收起伞，沿着湖边往家走。'))
