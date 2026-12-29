"""Prepare labelled UTF-8 JSONL splits without executing archive contents."""
import collections as c
import csv
import hashlib
import io
import json
import random
import re
import unicodedata
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw'
USER = ROOT / '资料'
OUT = ROOT / 'data/ready'
STATS = {}
AUDIT = c.Counter()
SEED = 42

def clean(s):
    s = re.sub(r'https?://[A-Za-z0-9./%?&=#_:+~-]+', '[URL]', s or '')
    return re.sub(r'\s+', ' ', s).strip()

def key(s):
    return re.sub(r'[\W_]', '', unicodedata.normalize('NFKC',s).lower())

def uid(s):
    return hashlib.sha256(s.encode()).hexdigest()[:20]

def entry(text, label, group, source, task):
    text = clean(text)
    return dict(id=uid(task+text), text=text, label=int(label), group_id=uid(group), source=source, task=task)

def save(rel, rows):
    dst = OUT / (rel+'.jsonl')
    dst.parent.mkdir(parents=True,exist_ok=True)
    counts = c.Counter()
    with dst.open('w',encoding='utf8',newline='\n') as out:
        for row in rows:
            row['split'] = dst.stem
            counts[str(row.get('label',row.get('class')))] += 1
            print(json.dumps(row,ensure_ascii=False),file=out)
    STATS[rel] = dict(n=sum(counts.values()),labels=dict(counts))
    print(rel,STATS[rel])

def main_splits(task, rows):
    # Merge questions sharing the same answer and posts with matching text fragments.
    parent = {}
    def root(x):
        while x in parent:
            parent[x]=parent.get(parent[x],parent[x])
            x=parent[x]
        return x
    def merge(a,b):
        a,b=root(a),root(b)
        if a!=b:
            parent[max(a,b)]=min(a,b)
    unique = {}
    bad = set()
    anchors = {}
    for r in rows:
        AUDIT[task+'_raw']+=1
        k=key(r['text'])
        if len(k)<4:
            AUDIT[task+'_short']+=1
            continue
        if k in unique:
            old=unique[k]
            if old['label']!=r['label']:
                bad.add(k)
            else:
                if len(k)>=20:
                    merge(old['group_id'],r['group_id'])
            AUDIT[task+'_repeated']+=1
            continue
        unique[k]=r
        if len(k)>=80:
            anchor=(k[:36],k[-36:])
            merge(r['group_id'],anchors.setdefault(anchor,r['group_id']))
    AUDIT[task+'_conflicting_keys']=len(bad)
    if task=='rumor':
        from sklearn.feature_extraction.text import TfidfVectorizer
        texts=list(unique)
        x=TfidfVectorizer(analyzer='char',ngram_range=(3,3)).fit_transform(texts)
        sim=(x@x.T).tocoo()
        for i,j,v in zip(sim.row,sim.col,sim.data):
            if i<j and v>=0.75:
                merge(unique[texts[i]]['group_id'],unique[texts[j]]['group_id'])
                AUDIT['rumor_similar_pairs']+=1
    groups=c.defaultdict(list)
    for k,r in unique.items():
        if k not in bad:
            r['group_id']=root(r['group_id'])
            groups[r['group_id']].append(r)
    ids=sorted(groups)
    rng=random.Random(SEED)
    # Pick a deterministic group assignment close to 70/15/15 for each class.
    a,b=round(.70*len(ids)),round(.85*len(ids))
    sizes={g:c.Counter(r['label'] for r in rows) for g,rows in groups.items()}
    totals=[sum(s[y] for s in sizes.values()) for y in (0,1)]
    best=float('inf')
    for _ in range(64):
        rng.shuffle(ids)
        parts=(ids[:a],ids[a:b],ids[b:])
        error=sum(abs(sum(sizes[g][y] for g in part)/totals[y]-target)
                  for part,target in zip(parts,(.70,.15,.15)) for y in (0,1))
        if error<best:
            chosen,best=parts,error
    for split,part in zip(('train','val','test'),chosen):
        batch=[r for g in part for r in groups[g]]
        rng.shuffle(batch)
        assert {r['label'] for r in batch}=={0,1}
        save(task+'/'+split,batch)
    return set(unique),set(anchors)

def hc3():
    with (RAW/'hc3.jsonl').open(encoding='utf8') as f:
        for i,line in enumerate(f):
            obj=json.loads(line)
            g=key(obj['question']) or str(i)
            for y,field in enumerate(('human_answers','chatgpt_answers')):
                for text in obj[field]:
                    yield entry(text,y,g,'hc3/'+obj.get('source','unknown'),'ai')

def ced():
    with zipfile.ZipFile(RAW/'ced.zip') as z:
        files={Path(i).name:i for i in z.namelist() if '/original-microblog/' in i and i.endswith('.json')}
        seen=set()
        for i in sorted(z.namelist()):
            folder=Path(i).parent.name
            if folder in ('non-rumor-repost','rumor-repost') and i.endswith('.json'):
                name=Path(i).name
                assert name in files and name not in seen
                seen.add(name)
                text=json.loads(z.read(files[name]))['text']
                yield entry(text,folder=='rumor-repost',name,'ced','rumor')
        assert seen==set(files)

def news(known):
    import openpyxl
    result=[]
    with zipfile.ZipFile(RAW/'crossfake.zip') as z:
        book=openpyxl.load_workbook(io.BytesIO(z.read('CrossFake-main/CrossFake_metadata.xlsx')),read_only=True,data_only=True)
        for y,kind in enumerate(('real','fake')):
            for r in book['news_'+kind].iter_rows(min_row=2,values_only=True):
                if not r[0] or r[10]!=kind+' news' or r[12]!='no':
                    continue
                path=f'CrossFake-main/body_text/ch_{kind}/{r[0]}.txt'
                if path not in z.namelist():
                    AUDIT['crossfake_missing']+=1
                    continue
                text=clean(z.read(path).decode('utf-8-sig'))
                if len(key(text))<4 or key(text) in known:
                    continue
                known.add(key(text))
                result.append(entry(text,y,kind+str(r[0]).split('_')[0],'crossfake','rumor'))
    random.Random(SEED).shuffle(result)
    save('rumor/external_news',result)

def extra_ai(known,anchors):
    path=USER/'chinese-ai-detection-dataset.zip'
    if not path.exists():
        return
    with zipfile.ZipFile(path) as z:
        # Test data take precedence. Hybrid is already a subset of test.csv.
        seen=set()
        for split in ('test','val','train'):
            rows=[]
            with io.TextIOWrapper(z.open(split+'.csv'),encoding='utf-8-sig',newline='') as f:
                for r in csv.DictReader(f):
                    AUDIT['extra_raw']+=1
                    src=r['source'].strip()
                    if src.lower().startswith('hc3'):
                        AUDIT['extra_hc3_source']+=1
                        continue
                    text=clean(r['text'])
                    k=key(text)
                    anchor=(k[:36],k[-36:]) if len(k)>=80 else k
                    if len(k)<4 or k in known or anchor in anchors or anchor in seen:
                        AUDIT['extra_excluded']+=1
                        continue
                    seen.add(anchor)
                    assert r['label'] in ('0','1')
                    item=entry(text,r['label'],k,src or 'unspecified','ai')
                    item['category']=r['category']
                    rows.append(item)
            save('ai_extra/'+split,rows)

def english():
    path=USER/'Fakenews-dataset-main.zip'
    if not path.exists():
        return
    with zipfile.ZipFile(path) as z:
        rows=[]
        for name in sorted(z.namelist()):
            if not name.endswith('.json'):
                continue
            kind=Path(name).stem
            assert kind in ('HF','HR','MF','MR')
            corpus=Path(name).parent.name
            for i,obj in json.loads(z.read(name)).items():
                text=clean(obj['text'])
                if text:
                    rows.append({'id':uid(name+i),'group_id':uid(corpus+str(obj['id'])),'text':text,'source':corpus,
                                 'class':kind,'label_ai':int(kind[0]=='M'),'label_fake':int(kind[1]=='F')})
        save('english/pool',rows)

if __name__=='__main__':
    ai=main_splits('ai',hc3())
    rumor=main_splits('rumor',ced())
    news(rumor[0])
    extra_ai(*ai)
    english()
    (ROOT/'reports').mkdir(exist_ok=True)
    (ROOT/'reports/data.json').write_text(json.dumps(dict(seed=SEED,sets=STATS,audit=AUDIT),indent=2),encoding='utf8')
