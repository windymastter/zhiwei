"""One entry point for offline preflight, explicit training and held-out evaluation."""
import os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',USE_TF='0',TOKENIZERS_PARALLELISM='false')
import argparse
import json
from pathlib import Path
import random
import re
import time

import numpy as np
from sklearn.metrics import classification_report,confusion_matrix
import torch
from torch import nn
from torch.utils.data import DataLoader

ROOT=Path(__file__).resolve().parents[1]
BASE='chinese-roberta-wwm-ext'
QWEN={'qwen05':'Qwen2.5-0.5B','qwen15':'Qwen2.5-1.5B'}
DEVICE='cuda' if torch.cuda.is_available() else 'cpu'
BF16=DEVICE=='cuda' and torch.cuda.is_bf16_supported()

def records(task,split):
    file=ROOT/'data/ready'/task/(split+'.jsonl')
    with file.open(encoding='utf8') as f:
        return [json.loads(s) for s in f]

def stats(text):
    sizes=[len(s) for s in re.split(r'[。！？!?]+',text) if s] or [0]
    n=max(1,len(text))
    grams=[text[i:i+3] for i in range(len(text)-2)]
    return [np.log1p(n),len(sizes),np.mean(sizes),np.std(sizes),len(set(text))/n,
            (len(grams)-len(set(grams)))/max(1,len(grams)),len(re.findall(r'[^\w\s]',text))/n]

class CNN(nn.Module):
    def __init__(self,vocab):
        super().__init__()
        self.embed=nn.Embedding(vocab,128,padding_idx=0)
        self.conv=nn.ModuleList(nn.Conv1d(128,96,k) for k in (2,3,4))
        self.fc=nn.Sequential(nn.Dropout(.3),nn.Linear(288,2))

    def forward(self,ids):
        x=self.embed(ids).transpose(1,2)
        return self.fc(torch.cat([layer(x).relu().amax(-1) for layer in self.conv],1))

class Fusion(nn.Module):
    def __init__(self,path,restore=False):
        super().__init__()
        from transformers import AutoConfig,AutoModel
        self.encoder=(AutoModel.from_config(AutoConfig.from_pretrained(path,local_files_only=True),add_pooling_layer=False)
                      if restore else AutoModel.from_pretrained(path,local_files_only=True,add_pooling_layer=False))
        self.proj=nn.Sequential(nn.Linear(7,32),nn.ReLU())
        self.head=nn.Sequential(nn.Dropout(.1),nn.Linear(self.encoder.config.hidden_size+32,2))

    def forward(self,tokens,x):
        semantic=self.encoder(**tokens).last_hidden_state[:,0]
        return self.head(torch.cat([semantic,self.proj(x)],1))

def neural(args,train,meta):
    from transformers import AutoTokenizer,AutoModelForSequenceClassification,AutoConfig
    name=args.model
    if name=='textcnn':
        if 'vocab' not in meta:
            import collections
            freq=collections.Counter(ch for r in train for ch in r['text'][:args.length])
            meta['vocab']={ch:i+2 for i,(ch,_) in enumerate(freq.most_common(20000))}
        vocab=meta['vocab']
        model=CNN(len(vocab)+2)
        def forward(text):
            ids=[[vocab.get(ch,1) for ch in t]+[0]*(args.length-len(t)) for t in text]
            return model(torch.tensor(ids,device=DEVICE))
        return model.to(DEVICE),forward

    path=ROOT/'models'/QWEN.get(name,BASE)
    if not path.is_dir():
        raise FileNotFoundError(f'缺少模型目录 {path}，请解压对应模型包')
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    if name=='fusion':
        model=Fusion(path,restore=getattr(args,'restore_full',False))
        if 'mean' not in meta:
            mat=np.asarray([stats(r['text'][:args.length]) for r in train])
            meta.update(mean=mat.mean(0).tolist(),std=mat.std(0).clip(min=1e-6).tolist())
    else:
        kw={}
        if name in QWEN:
            kw['torch_dtype']=torch.bfloat16 if BF16 else torch.float32
        if getattr(args,'restore_full',False) and name not in QWEN:
            model=AutoModelForSequenceClassification.from_config(AutoConfig.from_pretrained(path,num_labels=2,local_files_only=True))
        else:
            model=AutoModelForSequenceClassification.from_pretrained(path,num_labels=2,local_files_only=True,**kw)
        if name in QWEN:
            from peft import LoraConfig,get_peft_model,TaskType
            if tok.pad_token is None:
                tok.pad_token=tok.eos_token
            model.config.pad_token_id=tok.pad_token_id
            model.config.use_cache=False
            cfg=LoraConfig(task_type=TaskType.SEQ_CLS,r=8,lora_alpha=16,lora_dropout=.05,
                           target_modules=['q_proj','v_proj'],modules_to_save=['score'])
            model=get_peft_model(model,cfg)
    def forward(text):
        tokens=tok(text,truncation=True,max_length=args.length,padding=True,return_tensors='pt').to(DEVICE)
        if name=='fusion':
            x=(np.asarray([stats(t) for t in text])-meta['mean'])/meta['std']
            return model(tokens,torch.as_tensor(x,dtype=torch.float32,device=DEVICE))
        return model(**tokens).logits
    return model.to(DEVICE),forward

def score(rows,preds):
    y=[r['label'] for r in rows]
    report=classification_report(y,preds,labels=[0,1],output_dict=True,zero_division=0)
    report['confusion']=confusion_matrix(y,preds,labels=[0,1]).tolist()
    print('Macro-F1',report['macro avg']['f1-score'],'n',len(y))
    return report

def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task',choices=['ai','rumor','ai_extra'],default='ai')
    p.add_argument('--model',choices=['svm','textcnn','roberta','fusion',*QWEN],default='roberta')
    p.add_argument('--mode',choices=['check','train','eval'],default='check')
    p.add_argument('--split',choices=['test','external_news','extra_test'],default='test')
    p.add_argument('--epochs',type=int,default=3)
    p.add_argument('--batch',type=int)
    p.add_argument('--length',type=int,default=256)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if not 4<=a.length<=512 or a.epochs<1 or (a.batch is not None and a.batch<1):
        p.error('length 4..512, positive epochs and batch required')
    name=a.model
    a.batch=a.batch or {'qwen05':4,'qwen15':2,'textcnn':64}.get(name,8)
    out=a.output or ROOT/'runs'/f'{a.task}-{name}-{a.seed}'
    check=a.mode=='check'
    train_mode=a.mode=='train'
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    meta=dict(model=name,task=a.task,length=a.length,seed=a.seed,batch=a.batch,epochs=a.epochs)
    if check or train_mode:
        train=records(a.task,'train')
        if check:
            train=train[:4]
        else:
            out.mkdir(parents=True,exist_ok=False)
    else:
        train=[]
        meta=json.loads((out/'config.json').read_text(encoding='utf8'))
        if (meta['model'],meta['task'])!=(name,a.task):
            p.error('Model/task incompatible with saved run')
        a.length=meta['length']
    def visible(rows):
        return [r['text'][:a.length] for r in rows]
    if name=='svm':
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import make_pipeline
        from sklearn.svm import LinearSVC
        import joblib
        model=make_pipeline(TfidfVectorizer(analyzer='char',ngram_range=(2,4),max_features=200000,sublinear_tf=True),
                            LinearSVC(random_state=a.seed))
        if check:
            print('SVM analyzer OK',len(model[0].build_analyzer()(visible(train)[0])))
            return
        if train_mode:
            model.fit(visible(train),[r['label'] for r in train])
            joblib.dump(model,out/'model.joblib')
            write(out/'config.json',meta)
            val=records(a.task,'val')
            write(out/'val.json',score(val,model.predict(visible(val))))
            return
        model=joblib.load(out/'model.joblib')  # Only reopen your own local runs.
        def predict(rows):
            return model.predict(visible(rows)).tolist()
    else:
        model,forward=neural(a,train,meta)
        def batches(rows,shuffle=False):
            return DataLoader(rows,batch_size=a.batch,shuffle=shuffle,collate_fn=list)
        @torch.inference_mode()
        def predict(rows):
            model.eval()
            preds=[]
            for batch in batches(rows):
                z=forward(visible(batch))
                if not torch.isfinite(z).all():
                    raise ValueError('Nonfinite logits')
                preds.extend(z.argmax(1).tolist())
            return preds
        if check:
            assert len(predict(train[:2]))==2
            print(a.task,name,DEVICE,'forward OK')
            return
        if train_mode:
            from safetensors.torch import save_file
            val=records(a.task,'val')
            lr=1e-3 if name=='textcnn' else (1e-4 if name in QWEN else 2e-5)
            opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=lr)
            write(out/'config.json',dict(meta,lr=lr))
            best=-1
            for epoch in range(a.epochs):
                model.train()
                start=time.perf_counter()
                for i,batch in enumerate(batches(train,True)):
                    opt.zero_grad(set_to_none=True)
                    y=torch.tensor([r['label'] for r in batch],device=DEVICE)
                    with torch.autocast(device_type=DEVICE,dtype=torch.bfloat16,enabled=BF16):
                        loss=nn.functional.cross_entropy(forward(visible(batch)).float(),y)
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
                    opt.step()
                    if i%100==0:
                        print('epoch',epoch+1,'step',i,'loss',float(loss.detach()),flush=True)
                result=score(val,predict(val))
                result.update(epoch=epoch+1,seconds=time.perf_counter()-start)
                write(out/f'epoch-{epoch+1}.json',result)
                if result['macro avg']['f1-score']>best:
                    best=result['macro avg']['f1-score']
                    if name in QWEN:
                        model.save_pretrained(out/'adapter',save_embedding_layers=False)
                    else:
                        save_file({k:v.detach().cpu().contiguous() for k,v in model.state_dict().items()},out/'model.safetensors')
                    write(out/'val.json',result)
            return
        if name in QWEN:
            from peft import set_peft_model_state_dict
            from safetensors.torch import load_file
            set_peft_model_state_dict(model,load_file(out/'adapter/adapter_model.safetensors'))
        else:
            from safetensors.torch import load_file
            model.load_state_dict(load_file(out/'model.safetensors'))
    if a.split=='extra_test' and a.task=='ai':
        rows=records('ai_extra','test')
    elif a.split=='test' or (a.split=='external_news' and a.task=='rumor'):
        rows=records(a.task,a.split)
    else:
        p.error('extra_test requires ai, external_news requires rumor')
    preds=predict(rows)
    write(out/(a.split+'.json'),score(rows,preds))
    write(out/(a.split+'-predictions.json'),[dict(id=r['id'],label=r['label'],prediction=int(y)) for r,y in zip(rows,preds)])

if __name__=='__main__':
    main()
