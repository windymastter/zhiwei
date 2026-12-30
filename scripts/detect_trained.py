"""Use the two trained classifiers with the validation cutoffs. No network required."""
import os
import sys
from functools import lru_cache
import json
from pathlib import Path
from demo import gui

ROOT=Path(__file__).resolve().parents[1]
COMPACT=os.getenv("ZHIWEI_COMPACT")=="1"
RESEARCH=ROOT/("models/zhiwei-gated-v2" if COMPACT else "experiments/local-gated")

def has_bundle(task):
    if (COMPACT and task!='ai') or os.getenv('ZHIWEI_FUSION','1')!='1':
        return False
    return all((RESEARCH/task/f).is_file() for f in ('config.json','results.json','gate.safetensors'))

EXPERIMENT=ROOT/'experiments/first-gpu/runs'
if not EXPERIMENT.exists():
    EXPERIMENT=ROOT/'runs'

@lru_cache(maxsize=2)
def load(name):
    import torch
    from safetensors.torch import load_file
    from transformers import AutoTokenizer,AutoConfig,AutoModelForSequenceClassification
    folder=EXPERIMENT/name
    threshold=json.loads((folder/'decision.json').read_text(encoding='utf8'))['threshold']
    cfg=json.loads((folder/'config.json').read_text(encoding='utf8'))
    assert cfg['model']=='roberta'
    path=ROOT/'models/chinese-roberta-wwm-ext'
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
    config=AutoConfig.from_pretrained(path,num_labels=2,local_files_only=True)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    model=AutoModelForSequenceClassification.from_config(config)
    model.load_state_dict(load_file(folder/'model.safetensors'),strict=True,assign=True)
    model.to(device).eval()
    @torch.inference_mode()
    def encode(texts, features=True):
        tokens=tokenizer(texts,truncation=True,max_length=cfg['length'],padding=True,return_tensors='pt').to(device)
        with torch.autocast(device,dtype=torch.bfloat16,enabled=device=='cuda' and torch.cuda.is_bf16_supported()):
            if features:
                out=model.bert(**tokens)
                z=model.classifier(model.dropout(out.pooler_output)).float()
                return (z[:,1]-z[:,0]).cpu().numpy(),out.last_hidden_state[:,0].float().cpu().numpy()
            z=model(**tokens).logits.float()
            return (z[:,1]-z[:,0]).tolist()
    def predict(texts):
        return encode(texts,False)
    predict.encode=encode
    return predict,cfg['length'],threshold

def detect(text):
    import re, math
    text=re.sub(r'https?://[A-Za-z0-9./%?&=#_:+~-]+','[URL]',text)
    text=re.sub(r'\s+',' ',text).strip()
    if len(re.sub(r'[\W_]','',text))<4:
        return '文本太短，请补充上下文。'
    lines=[]
    for name,labels in [('ai-mixed-42',('更接近人工文本','有 AI 生成或混写特征')),
                        ('rumor-roberta-42',('微博谣言风险较低','微博谣言风险较高，建议核查'))]:
        if name=='ai-mixed-42' and has_bundle('ai'):
            from fusion_model import load_predictor
            predict,length,threshold=load_predictor('ai','weighted')
        else:
            predict,length,threshold=load(name)
        value=float(predict([text[:length]])[0])
        if not math.isfinite(value):
            raise ValueError('模型得分异常')
        score=1/(1+math.exp(-max(-80,min(80,value))))
        cutoff=1/(1+math.exp(-threshold))
        lines.append(f'{labels[int(value>threshold)]}    ·    正类分数 {score:.3f}    ·    阈值 {cutoff:.3f}')
    return '\n'.join(lines)

if __name__=='__main__':
    if len(sys.argv)>1:
        print(detect(' '.join(sys.argv[1:])))
    else:
        gui(detect,'文本来源与微博谣言风险','本地训练成果  ·  仅分析前 256 字（最多 256 词元）  ·  微博模型对一般新闻的识别能力有限。')
