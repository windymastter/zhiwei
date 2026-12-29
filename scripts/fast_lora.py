"""Accelerated LoRA classifier training with cached inputs and length buckets."""
import os
from run import ROOT, QWEN, BF16, records, neural, score, write
import argparse
import math
import random
import time
import numpy as np
import torch
from transformers import AutoTokenizer, get_cosine_schedule_with_warmup

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model',choices=list(QWEN),required=True)
    p.add_argument('--task',choices=['ai','rumor'],default='ai')
    p.add_argument('--epochs',type=int,default=2)
    p.add_argument('--batch',type=int,default=48)
    p.add_argument('--length',type=int,default=256)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--lr',type=float,default=1.5e-4)
    p.add_argument('--target',type=float,default=0.995)
    a=p.parse_args()
    assert BF16 and 0<a.length<=512 and a.batch>0 and a.epochs>0
    rng=random.Random(a.seed)
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    out=ROOT/'runs'/f'{a.task}-{a.model}-{a.seed}'
    out.mkdir(parents=True,exist_ok=False)
    meta=dict(vars(a),schedule='cosine',warmup_fraction=.06,rank=8,alpha=16,precision='bf16')
    write(out/'config.json',meta)
    os.environ['TOKENIZERS_PARALLELISM']='true'
    os.environ['RAYON_NUM_THREADS']='6'
    tokenizer=AutoTokenizer.from_pretrained(ROOT/'models'/QWEN[a.model],local_files_only=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token=tokenizer.eos_token

    def cache(rows):
        ids=tokenizer([r['text'][:a.length] for r in rows],padding='max_length',
                      max_length=a.length,truncation=True,return_tensors='pt')['input_ids']
        lengths=ids.ne(tokenizer.pad_token_id).sum(1).tolist()
        if min(lengths)<1:
            raise ValueError('empty tokenization')
        labels=torch.tensor([r['label'] for r in rows],device='cuda')
        print('ready',len(rows),'mean tokens',np.mean(lengths),flush=True)
        return ids.cuda(),labels,lengths

    def batches(data,training):
        ids,labels,lengths=data
        groups={}
        for i,n in enumerate(lengths):
            groups.setdefault(math.ceil(n/32)*32,[]).append(i)
        plan=[]
        for n,indices in groups.items():
            if training:
                rng.shuffle(indices)
            for i in range(0,len(indices),a.batch):
                plan.append((n,indices[i:i+a.batch]))
        if training:
            rng.shuffle(plan)
        for n,indices in plan:
            idx=torch.as_tensor(indices,device='cuda')
            yield ids.index_select(0,idx)[:,:n],labels.index_select(0,idx),indices

    val=records(a.task,'val')
    train_inputs=cache(records(a.task,'train'))
    val_inputs=cache(val)
    model,_=neural(a,[],meta)
    # Right padding cannot affect earlier token logits in a causal decoder.
    # Qwen's sequence head pools at the last non-pad token.
    def logits(ids):
        with torch.autocast('cuda',dtype=torch.bfloat16):
            return model(input_ids=ids,use_cache=False).logits.float()

    @torch.inference_mode()
    def validate():
        model.eval()
        pred=np.empty(len(val),dtype=int)
        for ids,_,indices in batches(val_inputs,False):
            z=logits(ids)
            assert torch.isfinite(z).all()
            pred[indices]=z.argmax(1).cpu().numpy()
        return score(val,pred.tolist())

    params=[p for p in model.parameters() if p.requires_grad]
    print('trainable',sum(p.numel() for p in params),flush=True)
    opt=torch.optim.AdamW(params,lr=a.lr,fused=True)
    from collections import Counter
    steps=sum(math.ceil(n/a.batch) for n in Counter(math.ceil(s/32) for s in train_inputs[2]).values())
    total=steps*a.epochs
    sched=get_cosine_schedule_with_warmup(opt,max(1,round(.06*total)),total)
    best=-1
    for epoch in range(a.epochs):
        model.train()
        start=time.perf_counter()
        seen=0
        for i,(ids,y,_) in enumerate(batches(train_inputs,True)):
            opt.zero_grad(set_to_none=True)
            loss=torch.nn.functional.cross_entropy(logits(ids),y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
            opt.step()
            sched.step()
            seen+=len(y)
            if i%50==0 or i==steps-1:
                print('epoch',epoch+1,i+1,'/',steps,'loss',round(loss.item(),5),
                      'rows/s',round(seen/(time.perf_counter()-start)), 'GB',round(torch.cuda.max_memory_allocated()/1e9,1),flush=True)
        result=validate()
        result.update(epoch=epoch+1,seconds=time.perf_counter()-start,peak_gpu_bytes=torch.cuda.max_memory_allocated())
        write(out/f'epoch-{epoch+1}.json',result)
        f1=result['macro avg']['f1-score']
        if f1>best:
            best=f1
            model.save_pretrained(out/'adapter',save_embedding_layers=False)
            write(out/'val.json',result)
        if best>=a.target:
            break

if __name__=='__main__':
    main()
