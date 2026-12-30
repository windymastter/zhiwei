"""Small-sample COVID news adaptation. Explicit event-disjoint outer predictions."""
import os
os.environ.update(OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2',OMP_NUM_THREADS='2')
import json
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.linear_model import LogisticRegression
from news_risk import features, transform, predict, article_text, analyze_news, STORE
from train_news import OUT, score, records

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=records('rumor','external_news')
    texts=[article_text(r['text']) for r in rows]
    y=np.array([r['label'] for r in rows])
    g=np.array([r['group_id'] for r in rows])
    x,s=features(texts)
    def fit(tr):
        p={'idf':np.log((1+len(tr))/(1+np.asarray(x[tr].sum(axis=0)).ravel()))+1,
           'mu':s[tr].mean(0),'sd':np.maximum(s[tr].std(0),.001),'cut':.5}
        m=LogisticRegression(C=4, class_weight='balanced',random_state=42,max_iter=300)
        m.fit(transform(x[tr],s[tr],p),y[tr])
        p.update(w=m.coef_[0],b=m.intercept_[0])
        return p
    outer=StratifiedGroupKFold(5,shuffle=True,random_state=42)
    preds=np.full(len(y),np.nan)
    folds=[]
    for tr,te in outer.split(texts,y,g):
        assert not set(g[tr])&set(g[te])
        params=fit(tr)
        preds[te]=predict([texts[i] for i in te],params)
        folds.append(dict(held_out=[rows[i]['id'] for i in te],**score(y[te],preds[te]>.5)))
    assert np.isfinite(preds).all()
    report=dict(method='event-disjoint 5-fold adaptation, not external testing',
                groups=len(set(g)),folds=folds,overall=score(y,preds>.5))
    if (STORE/'news.npz').exists():
        # Use only held-out scores for the article branch. The short model is
        # fitted on TrendFact, with CrossFake excluded from its training data.
        routed=preds>.5
        short=0
        for i,r in enumerate(rows):
            result=analyze_news(r['text'])
            if result is not None and result['kind']=='news':
                routed[i]=result['score']>result['cut']
                short+=1
        report['routing']=dict(short=short,article=len(y)-short,**score(y,routed))
        print('Routed',report['routing'])
    print([round(f['macro_f1'],4) for f in folds],report['overall'])
    (OUT/'article-oof.json').write_text(json.dumps(report,indent=2))
    np.savez_compressed(OUT/'article.npz',**fit(np.arange(len(y))))
if __name__=='__main__':main()
