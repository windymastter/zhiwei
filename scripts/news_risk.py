"""News/claim style model, separate from social-post scoring and evidence retrieval."""
import os
from importlib.util import find_spec
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / ('models/news-v1' if os.getenv('ZHIWEI_COMPACT') == '1' else 'experiments/news-v1')

def lead(text):
    t = re.sub(r'^(\s*(?:原标题|标题|新闻标题)[：:])?\s*', '', text)
    first = re.split(r'[\n。！？!?]|(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])', t, 1)[0]
    if len(first) < 12:
        first = re.split(r'[\n。！？!?]', t, 1)[0]
    return (first if len(first)>=10 else t)[:110].strip()

def features(texts):
    import numpy as np
    from sklearn.feature_extraction.text import HashingVectorizer
    from fusion_model import style
    v=HashingVectorizer(n_features=2**17,analyzer='char',ngram_range=(1,3),norm=None,
                        alternate_sign=False,binary=True)
    return v.transform(texts),np.array([style(t) for t in texts])

def transform(tokens,stats,params):
    from scipy.sparse import hstack,csr_matrix
    from sklearn.preprocessing import normalize
    import numpy as np
    body=normalize(tokens.multiply(params['idf']))
    shape=np.clip((stats-params['mu'])/params['sd'],-3,3)
    return hstack([body,csr_matrix(shape*.095)],format='csr')

@lru_cache(maxsize=2)
def params(name='news'):
    import numpy as np
    with np.load(STORE/(name+'.npz'),allow_pickle=False) as data:
        return dict(data)

def predict(texts,p):
    import numpy as np
    from scipy.special import expit
    x=transform(*features(texts),p)
    return expit(np.asarray(x@p['w']).ravel()+p['b'])

def article_text(t):
    # Do not feed URLs, publication metadata or the source labels to the expert.
    return re.sub(r'https?://\S+|\[URL\]', ' ', t)[:1500]

def analyze_news(text):
    first = lead(text)
    domain = bool(re.search(r'新冠|新型冠状病毒|冠状病毒|COVID[\s-]?19|SARS-CoV-2',text,re.I))
    long = len(text) >= 140
    article = domain and long
    name = 'article' if article else 'news'
    if not (STORE/(name+'.npz')).is_file() or not all(find_spec(k) for k in ('numpy','torch','sklearn','scipy')):
        return None
    sample = article_text(text) if article else first
    p = params(name)
    score = float(predict([sample],p)[0])
    return dict(kind=name,lead=first,score=score,cut=float(p['cut']),length=len(sample),
                limited=long and not article)
