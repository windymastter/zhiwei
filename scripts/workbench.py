"""Offline inference API and same-origin static web client."""
from __future__ import annotations
import gc
import hashlib
from importlib.util import find_spec
from collections import OrderedDict
import io
import zipfile
import json
import logging
import math
import os
import re
import threading
import time
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from detect_trained import EXPERIMENT, ROOT, RESEARCH, COMPACT, has_bundle, load
from mailcheck import inspect_mail
import access
from fastapi import Request as HttpRequest
import media_jobs
import factcheck
import portable_svm

app=FastAPI(title="知微 · 智能文本检测",docs_url=None,redoc_url=None,openapi_url=None)
access.install(app)
factcheck.install(app)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[access.HOST] if access.HOST else ["localhost","127.0.0.1","testserver"])
app.post("/api/v1/mail/analyze")(inspect_mail)

@app.get("/api/v1/capabilities")
def capabilities():
    return {"location":"server" if access.HOST else "local", "mail":"rules", "extension":not access.HOST,
            "news":factcheck.HISTORY.is_file(), "portable":PORTABLE,
            "image":media_jobs.has_media("image"),"video":media_jobs.has_media("video"),
            "limit":MAX_CHARS, "speech":(ROOT/"models/faster-whisper-base/model.bin").is_file() and find_spec("faster_whisper") is not None}

@app.get("/api/v1/extension.zip")
def extension():
    if access.HOST:
        raise HTTPException(404)
    data=io.BytesIO()
    with zipfile.ZipFile(data,"w",zipfile.ZIP_DEFLATED) as z:
        for name in ("manifest.json","background.js","panel.html","panel.js","panel.css"):
            z.write(ROOT/"extension"/name,name)
    return Response(data.getvalue(),media_type="application/zip",
                    headers={"Content-Disposition":"attachment; filename=zhiwei-extension.zip"})
LOCK=threading.Lock()
TASKS={"ai":"ai-mixed-42","rumor":"rumor-roberta-42"}
LABELS={"ai-mixed-42":"RoBERTa · 混合训练","ai-fusion-42":"RoBERTa · 特征融合",
        "ai-roberta-42":"RoBERTa · HC3","rumor-roberta-42":"RoBERTa · CED",
        "ai-qwen05-42":"Qwen2.5 0.5B · LoRA","ai-qwen15-42":"Qwen2.5 1.5B · LoRA",
        "rumor-qwen15-42":"Qwen2.5 1.5B · LoRA",
        **{f"{task}-{k}-42":n for task in TASKS for k,n in [("svm","TF-IDF + SVM"),("textcnn","TextCNN")]}}
MAX_CHARS=3000
LOG=logging.getLogger("uvicorn.error")
ADDITIONAL = {}

def installed(name):
    folder=EXPERIMENT/name
    files=["config.json","decision.json"]
    if "qwen" in name:
        base="Qwen2.5-0.5B" if "05" in name else "Qwen2.5-1.5B"
        files+=["adapter/adapter_model.safetensors"]
        if not (ROOT/"models"/base/"model.safetensors").is_file():return False
    elif "svm" in name:
        files.append("model.joblib")
    else:
        files.append("model.safetensors")
        if "textcnn" not in name:
            base=ROOT/"models/chinese-roberta-wwm-ext"
            if not ((base/"config.json").is_file() and any((base/k).is_file() for k in ("vocab.txt","tokenizer.json"))):
                return False
    return all((folder/f).is_file() for f in files)

# Never silently change the production classifiers if a deployment loses a mount.
PORTABLE=not COMPACT and (os.getenv("ZHIWEI_PORTABLE")=="1" or
         not all(installed(n) for n in TASKS.values()) or
         not all(find_spec(k) for k in ("torch","safetensors","transformers","sklearn")))
if PORTABLE:
    TASKS.update(ai="ai-svm-mix",rumor="rumor-svm-42")
    LABELS.update(portable_svm.NAMES)
for task in ("ai", "rumor"):
    if not PORTABLE and has_bundle(task):
        for key, title in (("gate","门控特征融合"), ("weighted","加权概率集成")):
            identifier = f"{task}-{key}-v2"
            ADDITIONAL[identifier] = (task, key)
            LABELS[identifier] = ("AI" if task=="ai" else "微博") + " · " + title
        if task=="ai":
            TASKS[task]="ai-weighted-v2"

def predictor(name):
    if PORTABLE:
        return portable_svm.load(name)
    if name in ADDITIONAL:
        from fusion_model import load_predictor
        return load_predictor(*ADDITIONAL[name])
    return load(name)

def enabled(name):
    if PORTABLE:
        return name in portable_svm.NAMES and portable_svm.file(name).is_file()
    return name in ADDITIONAL or (not (COMPACT and "qwen" in name) and installed(name))

class Request(BaseModel):
    text:str=Field(min_length=1,max_length=MAX_CHARS)
    mode:Literal["both","ai","rumor"]="both"
    explanation:Literal["auto","full","off"]="auto"

class Compare(Request):
    model:str=Field(max_length=40)

def clean(s):
    s=re.sub(r'https?://[A-Za-z0-9./%?&=#_:+~-]+','[URL]',s)
    return re.sub(r'\s+',' ',s).strip()

def sigmoid(x):
    if not math.isfinite(x):
        raise ValueError("Invalid score")
    return 1/(1+math.exp(-max(-80,min(80,x))))

def read(folder,filename):
    return json.loads((EXPERIMENT/folder/filename).read_text(encoding="utf8"))

def valid(s):
    return len(re.sub(r'[\W_]','',clean(s)))>=4

def chunks(text):
    """Keep raw character boundaries. Leave room for two BERT special tokens."""
    result=[]
    start=0
    while start<len(text):
        end=min(start+252,len(text))
        if end<len(text):
            # Avoid a last block consisting of a few characters or just punctuation.
            end=min(end,len(text)-40)
            prefix=text[start+140:end]
            breaks=list(re.finditer(r'[。！？!?；;\n]',prefix)) or list(re.finditer(r'[,，、 ]',prefix))
            if breaks:
                end=start+140+breaks[-1].end()
        if clean(text[start:end]):
            result.append((start,end))
        start=end
    return result

def phrases(s):
    # Start from clauses. Merge very short pieces and bound work for long inputs.
    parts=[]
    for m in re.finditer(r'[^，,。！？!?；;：:\n]+[，,。！？!?；;：:]*',s):
        text=m.group()
        a=m.start()+len(text)-len(text.lstrip())
        b=m.start()+len(text.rstrip())
        if a>=b or not re.search(r'\w',s[a:b]):
            continue
        while b-a>34:
            parts.append((a,a+18))
            a+=18
        if b-a<4 and parts:
            parts[-1]=(parts[-1][0],b)
        else:
            parts.append((a,b))
    while len(parts)>12:
        i=min(range(len(parts)-1),key=lambda j:parts[j+1][1]-parts[j][0])
        parts[i:i+2]=[(parts[i][0],parts[i+1][1])]
    if len(parts)==1 and parts[0][1]-parts[0][0]>=10:
        a,b=parts[0]
        mid=(a+b)//2
        parts=[(a,mid),(mid,b)]
    return [(a,b) for a,b in parts if valid(s[:a]+s[b:])]

def features(text):
    s=re.sub(r'\s+','',text)
    sentences=[part for part in re.split(r'[。！？!?\n]+',text) if re.search(r'\w',part)]
    grams=[s[i:i+3] for i in range(len(s)-2)]
    return {"characters":len(s),"sentences":len(sentences),"mean":round(len(s)/max(1,len(sentences)),1),
            "diversity":round(100*len(set(s))/max(1,len(s)),1),
            "repeat":round(100*(len(grams)-len(set(grams)))/max(1,len(grams)),1),
            "punct":round(100*len(re.findall(r'[^\w\s]',s))/max(1,len(s)),1)}

def batch(f,texts,size=12):
    if COMPACT:
        size=min(size,4)
    return [float(x) for i in range(0,len(texts),size) for x in f(texts[i:i+size])]

def summarize(values,weights,cut):
    score=sum(x*w for x,w in zip(values,weights))/sum(weights)
    return dict(score=score,cutoff=cut,positive=score>cut)

# Only called under LOCK. Retain numeric margins, never text, tokens or cookies.
_margins = OrderedDict()

def scored(f,texts,model,scope):
    order=list(dict.fromkeys(texts))
    values={}
    if scope:
        now=time.monotonic()
        while _margins and next(iter(_margins.values()))[0]<=now:
            _margins.popitem(last=False)
        keys={s:(scope,model,hashlib.sha256(s.encode()).digest()) for s in order}
        values.update({s:_margins[k][1] for s,k in keys.items() if k in _margins})
    missing=[s for s in order if s not in values]
    if COMPACT:
        missing.sort(key=len)
    for s,margin in zip(missing,batch(f,missing),strict=True):
        values[s]=sigmoid(margin)
        if scope:
            _margins[keys[s]]=(time.monotonic()+90,values[s])
            if len(_margins)>2048:
                _margins.popitem(last=False)
    return [values[s] for s in texts]

def candidates(rows,explanation):
    if explanation=='off':
        return []
    groups=[phrases(row) for row in rows]
    if COMPACT and explanation=='auto':
        # Cover every block first. Only score actual remove-and-recompute variants.
        for g in groups:
            g.sort(key=lambda span: span[1]-span[0],reverse=True)
        return [(i,*g[j]) for j in range(4) for i,g in enumerate(groups) if len(g)>j][:16]
    return [(i,a,b) for i,g in enumerate(groups) for a,b in g]

def analyze(text,mode,explanation="auto",scope=None):
    if not valid(text):
        raise HTTPException(422,"请至少输入 4 个汉字、字母或数字。")
    if not PORTABLE:
        import torch
    bounds=chunks(text)
    rows=[text[a:b] for a,b in bounds]
    inputs=[clean(row) for row in rows]
    weights=[len(s) for s in inputs]
    parts=[]
    variants=[]
    for i,a,b in candidates(rows,explanation):
        raw=rows[i]
        parts.append(dict(block=i,start=bounds[i][0]+a,end=bounds[i][0]+b,text=raw[a:b],delta={}))
        variants.append(clean(raw[:a]+raw[b:]))
    summary={}
    blocks=[dict(number=i+1,text=row,scores={}) for i,row in enumerate(rows)]
    models={task:predictor(name) for task,name in TASKS.items() if mode in ("both",task)}
    t=time.perf_counter()
    for task,(f,_,threshold) in models.items():
        t0=time.perf_counter()
        values=scored(f,inputs,TASKS[task],scope)
        ms=round(1000*(time.perf_counter()-t0),1)
        summary[task]={**summarize(values,weights,sigmoid(threshold)),"model":LABELS[TASKS[task]],"ms":ms}
        for i,value in enumerate(values):
            blocks[i]["scores"][task]=value
        scores=scored(f,variants,TASKS[task],scope)
        for frag,after in zip(parts,scores):
            frag["delta"][task]=values[frag["block"]]-after
    # Use Python string offsets throughout. The web client renders text tokens safely.
    chosen=[]
    for task in summary:
        relevance=lambda p:abs(p["delta"][task])
        for p in sorted(parts,key=relevance,reverse=True)[:4]:
            if relevance(p)>=.00005 and p not in chosen:
                chosen.append(p)
    chosen.sort(key=lambda p:p["start"])
    tokens=[]
    cursor=0
    for i,p in enumerate(chosen):
        if p['start']>cursor:
            tokens.append(dict(text=text[cursor:p['start']]))
        tokens.append(dict(text=p['text'],index=i))
        cursor=p['end']
    if cursor<len(text):
        tokens.append(dict(text=text[cursor:]))
    return dict(summary=summary,blocks=blocks,features=features(text),pieces=chosen,tokens=tokens,
                explanation="limited" if COMPACT and explanation=="auto" else "full" if explanation=="auto" else explanation,
                variants=len(variants),
                elapsed=round((time.perf_counter()-t)*1000),device="CUDA" if not PORTABLE and torch.cuda.is_available() else "CPU")

@lru_cache(maxsize=1)
def catalog():
    rows=[]
    for name,label in LABELS.items():
        task=name.split('-')[0]
        if PORTABLE and name in portable_svm.NAMES:
            if enabled(name):
                m=portable_svm.metadata(name)
                rows.append(dict(id=name,task=task,name=label,default=name==TASKS[task],available=True,
                                 main=m["test"],external=m["external"],recall=m["recall"],precision=m["precision"]))
            continue
        if name in ADDITIONAL:
            _,kind=ADDITIONAL[name]
            metrics=json.loads((RESEARCH/task/'results.json').read_text(encoding="utf8"))
            main=metrics['test'][kind]
            other=metrics['ai_extra' if task=='ai' else 'external_news'][kind]
        else:
            main=read(name,'test.json')['validation_cutoff']
            other=read(name,('extra_test' if task=='ai' else 'external_news')+'.json')['validation_cutoff']
        rows.append(dict(id=name,task=task,name=label,default=name==TASKS[task],available=enabled(name),
                         main=main['macro avg']['f1-score'],external=other['macro avg']['f1-score'],
                         recall=main['1']['recall'],precision=main['1']['precision']))
    return rows

@app.get("/api/status")
def status():
    return {"service":"zhiwei","models":catalog(),"limit":MAX_CHARS,"revision":os.getenv("ZHIWEI_REVISION","local")}

@app.post("/api/analyze")
def detect(body:Request,request:HttpRequest):
    cookie=request.cookies.get(access.accounts.COOKIE) if COMPACT and access.accounts.DB else None
    scope=hashlib.sha256(cookie.encode()).digest() if cookie else None
    with LOCK:
        try:
            return analyze(body.text,body.mode,body.explanation,scope)
        except HTTPException:
            raise
        except Exception:
            LOG.exception("Inference failed")
            raise HTTPException(503,"本地推理失败。请检查模型文件与可用显存，或重启平台。")

@app.post("/api/compare")
def compare(body:Compare):
    name=body.model
    if name not in LABELS or not valid(body.text):
        raise HTTPException(422,"请检查模型与输入文本。")
    if not enabled(name):
        raise HTTPException(409,"当前环境未安装此模型，请选择可用模型。")
    with LOCK:
        predict=None
        try:
            inputs=[clean(body.text[a:b]) for a,b in chunks(body.text)]
            if PORTABLE or name in TASKS.values() or name in ADDITIONAL or name=='ai-mixed-42':
                predict,_,cut=predictor(name)
            else:
                from benchmark import load_run
                _,predict=load_run(EXPERIMENT/name)
                cut=read(name,'decision.json')['threshold']
            start=time.perf_counter()
            margins=batch(predict,inputs,2 if 'qwen' in name else 12)
            result=summarize([sigmoid(m) for m in margins],[len(s) for s in inputs],sigmoid(cut))
            return {**result,'id':name,'ms':round((time.perf_counter()-start)*1000,1)}
        except Exception:
            LOG.exception("Comparison failed for %s",name)
            raise HTTPException(503,"该模型暂时不可用，请检查模型文件和可用显存。")
        finally:
            if 'qwen' in name or 'fusion' in name:
                import torch
                del predict
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

def timeline(rows, cancelled):
    # A few words of speech in isolation often produce spurious high scores.
    # Include adjacent lines from the same channel and explicitly expose context.
    work=[]
    def enough(s):
        return len(re.sub(r'[\W_]', '', clean(s))) >= 16
    for i,row in enumerate(rows):
        text=row["text"]
        if not enough(text):
            nearby=[r for r in rows if set(r["source"].split(" · ")).intersection(row["source"].split(" · "))
                    and row["start"]-5<=r["end"] and r["start"]<=row["end"]+5]
            context=" ".join(r["text"] for r in nearby)
            if len(context)<=3000 and enough(context):
                text=context
                row["context"]=context
        if enough(text):
            work.extend((i,clean(text[a:b])) for a,b in chunks(text))
    if not work:
        return
    values=[[] for _ in rows]
    for start in range(0,len(work),12):
        with LOCK:
            if cancelled():
                return
            predict,_,cut=predictor(TASKS["rumor"])
            part=work[start:start+12]
            for (idx,s),margin in zip(part,predict([s for _,s in part])):
                values[idx].append((sigmoid(margin),len(s)))
    for row,group in zip(rows,values):
        if group:
            row["risk"]=summarize(*zip(*group),sigmoid(cut))

media_jobs.install(app,timeline)
DIST=ROOT/'web/dist'
@app.get("/")
def home():
    return FileResponse(DIST/'index.html',headers={'Cache-Control':'no-cache'})
app.mount("/assets",StaticFiles(directory=DIST/"assets",check_dir=False),name="assets")

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8765,access_log=False)
