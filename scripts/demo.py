"""Offline HC3 demo. No online API, no persistence of user text."""
import os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',USE_TF='0')
from pathlib import Path
from functools import lru_cache
import sys

MODEL=Path(__file__).resolve().parents[1]/'models/chatgpt-detector-roberta-chinese'

@lru_cache(maxsize=1)
def load():
    import torch
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(MODEL,local_files_only=True).eval()
    assert model.config.id2label[1]=='ChatGPT'
    return tok,model.to('cuda' if torch.cuda.is_available() else 'cpu')

def detect(text):
    import torch
    if not text.strip():
        raise ValueError('请先输入文本')
    tok,model=load()
    ids=tok(text,return_tensors='pt',truncation=True,max_length=512).to(model.device)
    with torch.inference_mode():
        score=model(**ids).logits.softmax(-1)[0,1].item()
    if not 0<=score<=1:
        raise ValueError('模型返回了无效分数')
    desc='更接近 ChatGPT 回答' if score>=.5 else '更接近人工回答'
    return f'{desc}    |    ChatGPT 类别得分 {score:.4f}    |    {model.device.type.upper()}'

def gui(detector=detect, title='中文文本来源分析',
        detail='仅在本机处理  ·  HC3 中文问答模型  ·  最多读取前 512 个词元（含特殊标记）'):
    import tkinter as tk
    from tkinter import ttk
    from concurrent.futures import ThreadPoolExecutor
    root=tk.Tk()
    root.title('中文文本检测 · 离线体验')
    root.geometry('760x530')
    root.minsize(620,400)
    box=ttk.Frame(root,padding=22)
    box.pack(fill='both',expand=True)
    ttk.Label(box,text=title,font=('Microsoft YaHei',17,'bold')).pack(anchor='w')
    ttk.Label(box,text=detail,wraplength=565).pack(anchor='w',pady=10)
    field=tk.Text(box,wrap='char',font=('Microsoft YaHei',12),height=8,padx=10,pady=8,undo=True)
    field.pack(fill='both',expand=True)
    field.focus_set()
    result=tk.StringVar(value='粘贴中文正文后点击检测。首次加载模型需要一些时间。')
    pool=ThreadPoolExecutor(max_workers=1)
    def run():
        text=field.get('1.0','end').strip()
        if not text:
            result.set('请先输入文本')
            return
        btn.state(['disabled'])
        field.config(state='disabled')
        result.set('正在本地分析…')
        job=pool.submit(detector,text)
        def finish():
            if not job.done():
                root.after(100,finish)
                return
            try:
                result.set(job.result())
            except Exception as exc:
                result.set('加载或推理失败  '+str(exc)[:150])
            field.config(state='normal')
            btn.state(['!disabled'])
        finish()
    btn=ttk.Button(box,text='开始检测',command=run)
    btn.pack(anchor='w',pady=12)
    ttk.Label(box,textvariable=result,font=('Microsoft YaHei',11,'bold'),wraplength=560).pack(anchor='w')
    ttk.Label(box,text='分数仅描述模型倾向，无法证明作者身份、AI 写作占比或事实真伪。').pack(anchor='w',pady=(10,0))
    field.bind('<KeyRelease>',lambda e: result.set('文本已编辑，请重新检测。') if field['state']=='normal' else None)
    root.mainloop()

if __name__=='__main__':
    if len(sys.argv)>1:
        print(detect(' '.join(sys.argv[1:])))
    else:
        gui()
