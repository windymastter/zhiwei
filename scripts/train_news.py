"""Train on TrendFact claims only. CrossFake and CED remain evaluation-only."""
import os
os.environ.update(OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2',OMP_NUM_THREADS='2')
import json, hashlib, time
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score,confusion_matrix, classification_report
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.linear_model import LogisticRegression
from news_risk import ROOT, features, transform, predict, lead
from prepare import key
from run import records
from detect_trained import load

OUT=ROOT/'experiments/news-v1'
SOURCE=ROOT/'data/raw/trendfact/TrendFact.json'
VERSION='f0838d22138f341189602fb719998787875985fe'
def read_data():
    if not SOURCE.exists():
        import requests
        r=requests.get(f'https://huggingface.co/datasets/zxc123cc/TrendFact/resolve/{VERSION}/TrendFact.json',timeout=90)
        r.raise_for_status()
        SOURCE.parent.mkdir(parents=True,exist_ok=True)
        SOURCE.write_bytes(r.content)
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='8ceece813c8e4ab790b75e3754e049cbde9195c0d020d2d7b618824018464acc':
        raise ValueError('Unexpected TrendFact version')
    return json.loads(raw)

def evidence(row):
    d=row['evidence']
    return [d] if 'text' in d else [v for v in d.values() if isinstance(v,dict)]

def groups(rows):
    link=list(range(len(rows)))
    def root(i):
        while link[i]!=i:
            link[i]=link[link[i]]
            i=link[i]
        return i
    def join(i,j):
        a,b=root(i),root(j)
        if a!=b: link[max(a,b)]=min(a,b)
    seen={}
    for i,r in enumerate(rows):
        title=key(r.get('ori_title') or '')
        keys=[('claim',key(r['claim']))]
        if len(title)>=6:keys.append(('topic',title))
        for item in evidence(r):
            if len(item.get('url',''))>25:keys.append(('url',item['url'].split('#')[0]))
        for k in keys:join(i,seen.setdefault(k,i))
    x=TfidfVectorizer(analyzer='char',ngram_range=(2,3),dtype=np.float32).fit_transform(
        [key(r['claim']) for r in rows])
    for start in range(0,len(rows),256):
        sim=(x[start:start+256]@x.T).tocoo()
        for i,j in zip(sim.row[sim.data>=.66],sim.col[sim.data>=.66]):join(start+int(i),int(j))
    return np.array([root(i) for i in range(len(rows))])

def score(y,yp):
    r=classification_report(y,yp,output_dict=True,zero_division=0)
    return {'n':len(y),'macro_f1':r['macro avg']['f1-score'],'accuracy':r['accuracy'],
            'positive':r['1'],'confusion':confusion_matrix(y,yp,labels=[0,1]).tolist()}

def claim_rows(ext,ced):
    blocked={key(lead(r['text'])) for r in ext+ced}
    return [r for r in read_data() if int(r['label'])<2 and len(key(r['claim']))>=5 and key(lead(r['claim'])) not in blocked]

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    ext=records('rumor','external_news')
    ced=records('rumor','test')
    rows=claim_rows(ext,ced)
    text=[lead(r['claim']) for r in rows]
    y=np.array([int(r['label']) for r in rows])
    g=groups(rows)
    strata=[f"{r['domain']}-{lab}" for lab,r in zip(y,rows)]
    folds=list(StratifiedGroupKFold(n_splits=6,shuffle=True,random_state=42).split(text,strata,g))
    test,val=folds[0][1],folds[1][1]
    tr=np.concatenate([f[1] for f in folds[2:]])
    assert not (set(g[tr])&set(g[test]) or set(g[tr])&set(g[val]) or set(g[test])&set(g[val]))
    print('sizes',len(tr),len(val),len(test),'groups',len(set(g)),flush=True)
    np.savez(OUT/'split.npz',train=tr,val=val,test=test,groups=g)
    x,s=features(text)
    evaluate(rows,ext,ced,y,g,tr,val,test,x,s)

def fit_claims(x,s,y,tr,val):
    p={'idf':np.log((1+len(tr))/(1+np.asarray(x[tr].sum(axis=0)).ravel()))+1,
       'mu':s[tr].mean(0),'sd':np.maximum(s[tr].std(0),.001)}
    X=transform(x,s,p)
    start=time.perf_counter()
    best=None
    for reg in (0.5,2,8):
        clf=LogisticRegression(C=reg,max_iter=350,class_weight='balanced',random_state=42)
        clf.fit(X[tr],y[tr])
        v=clf.predict_proba(X[val])[:,1]
        for cut in np.linspace(.2,.8,121):
            rank=(f1_score(y[val],v>cut,average='macro'),-abs(cut-.5))
            if best is None or rank>best[0]:
                best=(rank,reg,float(cut),clf)
    rank,reg,cut,clf=best
    p.update(w=clf.coef_[0],b=clf.intercept_[0],cut=cut)
    return p,reg,rank[0],time.perf_counter()-start

def evaluate(rows,ext,ced,y,g,tr,val,test,x,s):
    p,reg,val_f1,elapsed=fit_claims(x,s,y,tr,val)
    cut=p['cut']
    np.savez_compressed(OUT/'news.npz',**p)
    report=dict(train=len(tr),val=len(val),test=len(test),groups=len(set(g)),C=reg,
                threshold=cut,val_f1=val_f1,fit_seconds=elapsed)
    roberta,_,basecut=load('rumor-roberta-42')
    for name,items in [('trend',[rows[i] for i in test]),('news',ext),('ced',ced)]:
        texts=[r.get('claim') or r['text'] for r in items]
        labels=np.asarray([int(r['label']) for r in items])
        main=np.concatenate([roberta([t[:256] for t in texts[i:i+24]]) for i in range(0,len(texts),24)])
        heads=[lead(t) for t in texts]
        probs=predict(heads,p)
        report[name]=dict(previous=score(labels,main>basecut),candidate=score(labels,probs>cut))
        if name=='trend':
            for d in sorted({r['domain'] for r in items}):
                idx=[i for i,r in enumerate(items) if r['domain']==d]
                report['trend'][d]=score(labels[idx],probs[idx]>cut)
        print(name,[(k,round(v['macro_f1'],4),v['confusion']) for k,v in report[name].items()],flush=True)
    (OUT/'evaluation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')

if __name__=='__main__':main()
