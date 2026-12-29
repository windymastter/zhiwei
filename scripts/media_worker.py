"""One short-lived offline media decoder per job. stdin is bytes, stdout is JSON lines."""
import io
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

# Keep the Anaconda MKL runtime out of CTranslate2's OpenMP thread pool.
os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2", MKL_THREADING_LAYER="SEQUENTIAL")
ROOT = Path(__file__).resolve().parents[1]
ASR = ROOT / "models/faster-whisper-base"


def send(**data):
    print(json.dumps(data, ensure_ascii=True, allow_nan=False), flush=True)


class Invalid(Exception):
    pass


@lru_cache(maxsize=1)
def ocr():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, max_side_len=1600)


def lines(image):
    import numpy as np
    width, height = image.size
    if min(width, height) < 12 or max(width, height) > min(width, height)*50:
        return []
    image.thumbnail((1800, 1800))
    w, h = image.size
    result, _ = ocr()(np.asarray(image.convert("RGB"))[:, :, ::-1].copy())
    return [dict(text=s[:1000], confidence=round(float(score), 3),
                 box=[[round(x/w,5), round(y/h,5)] for x,y in box])
            for box,s,score in (result or []) if s.strip()]


def image_job(data):
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(data), formats=["PNG","WEBP","JPEG"]) as img:
        if img.width*img.height > 20000000 or getattr(img,"is_animated",False):
            raise Invalid("仅支持 2,000 万像素以内的静态图片。")
        img = ImageOps.exif_transpose(img)
        if "A" in img.getbands():
            rgba=img.convert("RGBA")
            img=Image.new("RGB",img.size,"white")
            img.paste(rgba,mask=rgba.getchannel("A"))
        send(progress=40, phase="正在识别图片文字")
        rows=lines(img)
        if len(rows)>400 or sum(len(r["text"]) for r in rows)>20000:
            raise Invalid("图片文字过多，请分区域截图后重试。")
        return dict(rows=rows, width=img.width, height=img.height)


def video_job(data, speech):
    import av
    import numpy as np
    if data[4:8] == b"ftyp":
        fmt = "mov"
    elif data[:4] == b"\x1aE\xdf\xa3":
        fmt = "matroska"
    else:
        raise Invalid("视频格式不符，请上传 MP4 或 WebM。")
    notes, rows = [], []
    def add(source, start, end, text):
        text=re.sub(r"\s+"," ",text).strip()
        if not text or start>duration:
            return
        if len(rows)>=800 or len(text)>3000:
            raise Invalid("字幕内容过长，请剪辑后再试。")
        rows.append(dict(source=source,start=round(max(0,start),2),
                         end=round(min(duration,max(start+.1,end)),2), text=text))

    with av.open(io.BytesIO(data), format=fmt, options={"protocol_whitelist":"pipe"}) as media:
        if not media.streams.video or not media.duration or not 0 < media.duration <= 180*av.time_base:
            raise Invalid("请选择时长可读且不超过 3 分钟的视频。")
        duration=media.duration / av.time_base
        video=media.streams.video[0]
        if not 0 < video.width*video.height <= 1920*1080 or max(video.width,video.height)>1920:
            raise Invalid("请将视频分辨率调整至 1080p 以内。")
        video.thread_count=2
        streams=[video]
        audio=next(iter(media.streams.audio),None)
        sub=next((s for s in media.streams.subtitles if s.codec_context.name in ("mov_text","subrip","ass","webvtt","srt")),None)
        if sub is not None:
            streams.append(sub)
        if speech and audio is not None:
            streams.append(audio)
            pcm=np.zeros(int(duration*16000)+1,dtype=np.float32)
            resampler=av.AudioResampler(format="fltp", layout="mono", rate=16000)
        offset=(media.start_time or 0)/av.time_base
        last=-10
        last_thumb=None
        count=0
        frame_count=0
        next_probe=0
        for packet in media.demux(streams):
            if packet.stream is sub:
                if packet.pts is None:
                    continue
                start=float(packet.pts*packet.time_base)-offset
                for rect in packet.decode():
                    msg=getattr(rect,"dialogue",b"") or getattr(rect,"text",b"")
                    s=re.sub(r"\{[^}]*\}", "", msg.decode("utf8","replace")).replace(r"\N"," ")
                    add("字幕",start,start+float((packet.duration or 0)*packet.time_base),s)
            elif packet.stream is audio:
                for f in packet.decode():
                    for out in resampler.resample(f):
                        pos=max(0,round(((out.time or 0)-offset)*16000))
                        a=out.to_ndarray().reshape(-1)
                        n=min(len(pcm)-pos,len(a))
                        if n>0:
                            pcm[pos:pos+n]=a[:n]
            else:
                for f in packet.decode():
                    frame_count+=1
                    if frame_count>13000 or f.width*f.height>1920*1080:
                        raise Invalid("帧数或分辨率过高，请先压缩。")
                    t=max(0,(f.time or 0)-offset)
                    if t>duration+1:
                        raise Invalid("视频时间信息异常，请重新编码。")
                    if t<next_probe:
                        continue
                    next_probe=t+.48
                    thumb=f.reformat(width=32,height=18,format="gray").to_ndarray().astype(float)
                    diff=255 if last_thumb is None else np.abs(last_thumb-thumb).mean()
                    if t-last<2.95 and (diff<30 or t-last<1.45):
                        continue
                    last=t
                    count+=1
                    send(progress=10+round(53*t/duration),phase=f"正在读取第 {count} 个画面")
                    last_thumb=thumb
                    img=f.to_image()
                    if getattr(f,"rotation",0) in (90,-90,180,-180):
                        img=img.rotate(f.rotation,expand=True)
                    text=" ".join(r["text"] for r in lines(img))
                    add("画面", t,t+3,text)
        if not frame_count:
            raise Invalid("没有可读取的视频画面。")
        if audio is None:
            notes.append("无音轨")
        elif not speech:
            notes.append("未启用语音转写")
        elif not (ASR/"model.bin").exists():
            notes.append("语音模型未安装")
        else:
            send(progress=68, phase="正在转写语音")
            try:
                from faster_whisper import WhisperModel
                model=WhisperModel(str(ASR),device="cpu",compute_type="int8",cpu_threads=4,local_files_only=True)
                segments,_=model.transcribe(pcm,beam_size=3,language="zh",vad_filter=True,condition_on_previous_text=False)
                for seg in segments:
                    add("语音",seg.start,seg.end,seg.text)
                    send(progress=68+int(18*min(seg.end/duration,1)),phase="正在转写语音")
                if not any(r["source"]=="语音" for r in rows):
                    notes.append("未识别出清晰语音")
            except Exception:
                notes.append("语音转写未完成，请检查模型与音轨")
    # Merge overlapping copies only. Preserve a list of sources for every segment.
    merged=[]
    for row in sorted(rows,key=lambda r:r["start"]):
        key=re.sub(r"[\W_]","",row["text"]).lower()
        hit=next((v for v in reversed(merged) if key and v["key"]==key and row["start"]<=v["end"]+.55),None)
        if hit:
            hit["end"]=max(hit["end"],row["end"])
            if row["source"] not in hit["source"]:
                hit["source"]+=" · "+row["source"]
        else:
            merged.append(dict(**row,key=key))
    for r in merged:
        del r["key"]
    if sum(len(r["text"]) for r in merged)>30000:
        raise Invalid("提取的文字超过 3 万字，请分段上传。")
    return dict(rows=merged, samples=count, duration=round(duration,2), notes=notes)


if __name__=="__main__":
    try:
        content=sys.stdin.buffer.read()
        send(progress=8,phase="正在检查媒体文件")
        result=image_job(content) if sys.argv[1]=="image" else video_job(content,sys.argv[2]=="1")
        send(result=result)
    except Invalid as exc:
        send(error=str(exc))
    except Exception as exc:
        send(error="媒体解码或识别失败，请检查文件格式及依赖。",reason=type(exc).__name__)
