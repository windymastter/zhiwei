"""Match locally against a periodically refreshed, preapproved source index."""
import json
import math
import re
import threading
import time
import unicodedata
from collections import Counter
from functools import lru_cache
from urllib.parse import urlsplit
from fastapi import HTTPException
from pydantic import BaseModel,Field
import fact_sync
from news_risk import STORE, analyze_news
from detect_trained import COMPACT

LIVE=STORE/'feed/live.json' if COMPACT else fact_sync.PATH
HISTORY=STORE/'archive.json'
sync_lock=threading.Lock()
infer_lock=threading.Lock()

class Query(BaseModel):
    text:str=Field(min_length=4,max_length=3000)
    claim:str=Field(default='',max_length=160)

def norm(s):
    # Keep negation, numbers, inequality signs and decimal points for exact decisions.
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',s).casefold()).strip('。')

def grams(s):
    chars=re.sub(r'[\W_]+','',norm(s))
    return {chars[i:i+2] for i in range(len(chars)-1)}

def safe_url(s):
    if not isinstance(s,str) or re.search(r'[\x00-\x20\\]',s):return False
    try:
        u=urlsplit(s)
        return bool(u.scheme in ('http','https') and u.hostname and u.netloc==u.hostname
                    and re.fullmatch(r'[A-Za-z0-9.-]+\.[A-Za-z]{2,}',u.hostname)
                    and not u.hostname.endswith(('.localhost','.local','.internal')))
    except ValueError:return False

def stamp(path):
    try:return path.stat().st_mtime_ns
    except FileNotFoundError:return 0

@lru_cache(maxsize=2)
def index(live_stamp,archive_stamp):
    feed=fact_sync.read(LIVE)
    history=fact_sync.read(HISTORY)
    entries=[]
    freq=Counter()
    for r in feed.get('rows',[])+history.get('rows',[]):
        if not safe_url(r.get('url')):continue
        g=grams(r['claim'])
        if len(g)<2:continue
        entries.append((r,g,norm(r['claim'])))
        freq.update(g)
    return feed,entries,{k:math.log(1+len(entries)/v) for k,v in freq.items()}

def search(q,entries,idf):
    query=grams(q)
    if len(query)<2:return [],'unknown'
    unseen=math.log(1+len(entries))
    weights={k:idf.get(k,unseen) for k in query}
    qsum=sum(weights.values())
    ranked=[]
    same=norm(q)
    for r,g,exact in entries:
        common=query & g
        hit=exact==same
        if not hit and len(common)<max(3,.32*min(len(g),len(query))):continue
        shared=sum(weights[k] for k in common)
        sim=2*shared/(qsum+sum(idf[k] for k in g))
        if not hit and sim<.34:continue
        ranked.append((hit,sim,r))
    ranked.sort(key=lambda row:(row[0],row[1],row[2]['kind']=='live',row[2]['date']),reverse=True)
    verdicts={r['stance'] for hit,_,r in ranked if hit and r['stance'] in ('support','refute')}
    if len(verdicts)==2:status='conflict'
    elif verdicts:status=next(iter(verdicts))
    else:status='unknown'
    rows=[]
    seen=set()
    for hit,sim,r in ranked:
        if r['url'] in seen:continue
        seen.add(r['url'])
        rows.append({**r,'exact':hit,'similarity':round(sim,3)})
        if len(rows)>=6:break
    return rows,status

def check(body:Query):
    text=body.text.strip()
    if len(grams(text))<2:raise HTTPException(422,'请补充更完整的新闻内容。')
    with infer_lock:
        risk=analyze_news(text)
    # A model's truncated input can discard a question mark or a trailing
    # qualification. Preserve the complete first sentence for evidence lookup.
    first=re.sub(r'^(?:原标题|标题|新闻标题)[：:]\s*','',text)
    claim=body.claim.strip() or re.split(r'[\n。！!]|(?<=[?？])',first,1)[0].strip()[:160]
    if len(grams(claim))<2:raise HTTPException(422,'请输入具体的待核查说法。')
    feed,entries,idf=index(stamp(LIVE),stamp(HISTORY))
    if not COMPACT and time.time()-feed.get('attempt',0)>1800 and sync_lock.acquire(False):
        try:
            if time.time()-fact_sync.read(LIVE).get('attempt',0)>1800:
                fact_sync.refresh(LIVE)
        except OSError:pass
        finally:sync_lock.release()
        feed,entries,idf=index(stamp(LIVE),stamp(HISTORY))
    rows,status=search(claim,entries,idf)
    sources=feed.get('sources',{})
    current=sum(0<=time.time()-v<5400 for v in sources.values())
    suggestions=list(dict.fromkeys(r['claim'] for r in feed.get('rows',[]) if r['stance']=='refute'))[:3]
    return dict(claim=claim,status=status,risk=risk,items=rows,examples=suggestions,archive=HISTORY.is_file(),
                entries=len(entries),lastSync=max(sources.values(),default=0),sources=current,
                fresh=current==len(fact_sync.FEEDS) and not feed.get('failed'))

def install(app):
    app.post('/api/v1/news/check')(check)
