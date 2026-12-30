"""Local academic use only. CHECKED (Yang et al.) baseline splits, no raw republication."""
import hashlib
from collections import Counter
import json
import requests
from prepare import ROOT, key, clean, entry
from run import records

REV = 'ff3055c4a3c1ebeac80a1e94050490048dfe583f'
SHA = {
    'train':'060747c948080717927920f64f7dcf210b36fa435911b6fc8b51282f270abafb',
    'dev':'91bcf95aded1804b47a9ecd7eb2a4404e7bc26156ddb4fdbb6e96f9fe6c7072f',
    'test':'1f2e301564d09edfa9435a019d448236816887f71c268a8a6b2b8a568418c197'
}

def main():
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(ROOT/'models/chinese-roberta-wwm-ext',local_files_only=True)
    raw=ROOT/'data/raw/checked'
    out=ROOT/'data/fusion/checked'
    for folder in (raw,out): folder.mkdir(parents=True,exist_ok=True)
    seen=set()
    def reserve(text):
        t=clean(text)[:256]
        k=key(t)
        keys=[k,tuple(tok(t,truncation=True,max_length=256)['input_ids'])]
        if len(k)>=60: keys.extend([('start',k[:48]),('end',k[-48:])])
        if len(k)<8 or any(v in seen for v in keys): return False
        seen.update(keys)
        return True
    for split in ['train','val','test','external_news']:
        for r in records('rumor',split): reserve(r['text'])
    for split in ['test','dev','train']:
        f=raw/(split+'.txt')
        if not f.exists():
            url=f'https://raw.githubusercontent.com/cyang03/CHECKED/{REV}/baseline/data/new_{split}.txt'
            response=requests.get(url,timeout=30)
            response.raise_for_status()
            f.write_bytes(response.content)
        if hashlib.sha256(f.read_bytes()).hexdigest()!=SHA[split]: raise ValueError(f)
        dest='val' if split=='dev' else split
        counts=Counter()
        with (out/(dest+'.jsonl')).open('w',encoding='utf8') as fp:
            for line in f.read_text(encoding='utf8').splitlines():
                text,label=line.rsplit('\t',1)
                assert label in ('real','fake')
                if not reserve(text): continue
                row=entry(text,label=='fake',key(text),'checked','rumor')
                counts[label]+=1
                print(json.dumps(row,ensure_ascii=False),file=fp)
        print(dest,counts)

if __name__=='__main__': main()
