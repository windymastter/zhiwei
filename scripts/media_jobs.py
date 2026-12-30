"""One media queue. Job reads/deletes require the separate per-job owner token."""
import json
import logging
from importlib.util import find_spec
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException, Request

WORKER=Path(__file__).with_name("media_worker.py")
pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="media")
slots=threading.BoundedSemaphore(3)
jobs={}
guard=threading.Lock()
LOG=logging.getLogger("uvicorn.error")


def remove(job_id):
    with guard:
        rec=jobs.pop(job_id,None)
        if rec:
            rec.pop("data",None)
            proc=rec.get("proc")
            if proc and proc.poll() is None:
                proc.kill()


def execute(job_id,score):
    timer=None
    try:
        with guard:
            rec=jobs.get(job_id)
            if not rec:
                return
            proc=rec["proc"]=subprocess.Popen(
                [sys.executable,"-X","utf8",str(WORKER),rec["kind"],rec["speech"]],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            payload=rec.pop("data")
        timer=threading.Timer(480,proc.kill)
        timer.daemon=True
        timer.start()
        result=None
        with proc:
            with proc.stdin:
                proc.stdin.write(payload)
            del payload
            for line in proc.stdout:
                if not line.startswith(b"{"):
                    continue
                event=json.loads(line)
                if "error" in event:
                    rec["state"]=dict(status="error",message=event["error"])
                    return
                if "result" in event:
                    result=event["result"]
                else:
                    rec["state"]=dict(status="processing",**event)
        if result is None or proc.returncode:
            raise RuntimeError("decoder exited")
        if rec["kind"]=="video" and result["rows"] and job_id in jobs:
            rec["state"]=dict(status="processing",progress=91,phase="正在分析时间轴内容")
            try:
                score(result["rows"],lambda:job_id not in jobs)
            except Exception:
                LOG.warning("Timeline scoring unavailable")
                result["notes"].append("部分片段未完成文本检测，可手动复核")
        rec["state"]=dict(status="done",progress=100,result=result)
    except Exception as exc:
        if job_id in jobs:
            LOG.warning("Media processing failed: %s",type(exc).__name__)
            jobs[job_id]["state"]=dict(status="error",message="文件无法解码或任务超时，请更换文件后重试。")
    finally:
        if timer:
            timer.cancel()
        slots.release()
        if job_id in jobs:
            expiry=threading.Timer(600,remove,args=(job_id,))
            expiry.daemon=True
            expiry.start()


def has_media(kind):
    packages=["rapidocr_onnxruntime","cv2","onnxruntime","numpy","PIL"]
    if kind=="video":packages.append("av")
    return all(find_spec(pkg) is not None for pkg in packages)

def install(app,score):
    @app.post("/api/v1/jobs",status_code=202)
    async def create(request: Request):
        kind=request.headers.get("x-media-kind")
        if kind not in ("image","video"):
            raise HTTPException(422,"未知媒体类型。")
        if not has_media(kind):
            raise HTTPException(503,"未安装媒体组件。请在源码版安装 requirements-media.txt。")
        if not slots.acquire(blocking=False):
            raise HTTPException(429,"媒体任务较多，请稍后再试。")
        job_id=secrets.token_hex(16)
        token=secrets.token_urlsafe(24)
        try:
            limit=(10 if kind=="image" else 100)*1024**2
            payload=bytearray()
            async for chunk in request.stream():
                if len(payload)+len(chunk)>limit:
                    raise HTTPException(413,"文件超过限制。")
                payload.extend(chunk)
            if kind=="image":
                ok=payload.startswith((b"\x89PNG\r\n\x1a\n",b"\xff\xd8\xff")) or (
                    payload[:4]==b"RIFF" and payload[8:12]==b"WEBP")
            else:
                ok=payload[4:8]==b"ftyp" or payload[:4]==b"\x1aE\xdf\xa3"
            if not ok:
                raise HTTPException(415,"文件内容与支持的媒体格式不符。")
            with guard:
                if len(jobs)>=30:
                    raise HTTPException(429,"任务缓存已满，请稍后重试。")
                jobs[job_id]=dict(token=token,kind=kind,data=payload,
                    speech="1" if request.headers.get("x-speech")=="1" else "0",
                    state=dict(status="queued",phase="等待处理",progress=3))
            pool.submit(execute,job_id,score)
        except BaseException:
            remove(job_id)
            slots.release()
            raise
        return {"id":job_id,"token":token}

    @app.api_route("/api/v1/jobs/{job_id}",methods=["GET","DELETE"])
    def job(job_id:str,request:Request):
        rec=jobs.get(job_id)
        if not rec or not secrets.compare_digest(request.headers.get("x-job-token","").encode(),rec["token"].encode()):
            raise HTTPException(404,"任务不存在或已过期。")
        if request.method=="DELETE":
            remove(job_id)
            return {"status":"removed"}
        return rec["state"]
