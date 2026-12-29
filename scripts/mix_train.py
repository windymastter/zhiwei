"""Separate mixed-domain RoBERTa experiment, independent of the HC3 baseline."""
import time
import random
import numpy as np
from run import ROOT, BASE, records, write, score, torch, BF16
from safetensors.torch import save_file
from transformers import AutoTokenizer,AutoModelForSequenceClassification,get_cosine_schedule_with_warmup

def main():
    assert BF16
    seed=42
    rng=random.Random(seed)
    torch.manual_seed(seed)
    batch=64
    epochs=2
    lr=2e-5
    out=ROOT/'runs/ai-mixed-42'
    out.mkdir(parents=True,exist_ok=False)
    path=ROOT/'models'/BASE
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(path,local_files_only=True,num_labels=2).cuda()
    def combine(split):
        return records('ai',split)+records('ai_extra',split)
    train=combine('train')
    validation=combine('val')
    def encode(rows):
        enc=tokenizer([r['text'][:256] for r in rows],padding='max_length',max_length=256,
                      truncation=True,return_tensors='pt')
        return enc.input_ids.cuda(),enc.attention_mask.cuda(),torch.tensor([r['label'] for r in rows],device='cuda')
    def forward(data,idx):
        ids,mask,labels=data
        ix=torch.as_tensor(idx,device='cuda')
        with torch.autocast('cuda',dtype=torch.bfloat16):
            logits=model(input_ids=ids[ix],attention_mask=mask[ix]).logits.float()
        return logits,labels[ix]
    def batches(rows,b):
        return [rows[i:i+b] for i in range(0,len(rows),b)]
    @torch.inference_mode()
    def validate():
        model.eval()
        preds=[]
        for idx in batches(list(range(len(validation))),128):
            z,_=forward(valid_data,idx)
            assert torch.isfinite(z).all()
            preds.extend(z.argmax(-1).tolist())
        split=len(records('ai','val'))
        s1=score(validation[:split],preds[:split])
        s2=score(validation[split:],preds[split:])
        return {'ai':s1,'ai_extra':s2,'balanced_macro_f1':(s1['macro avg']['f1-score']+s2['macro avg']['f1-score'])/2}
    write(out/'config.json',dict(model='roberta',task='ai',training_data=['ai','ai_extra'],lr=lr,batch=batch,
                                 seed=seed,epochs=epochs,length=256,schedule='cosine',warmup_fraction=0.06))
    print('Mixed train and validation counts',len(train),len(validation),flush=True)
    train_data=encode(train)
    valid_data=encode(validation)
    opt=torch.optim.AdamW(model.parameters(),lr=lr,fused=True)
    steps=epochs*((len(train)+batch-1)//batch)
    schedule=get_cosine_schedule_with_warmup(opt,int(.06*steps),steps)
    order=list(range(len(train)))
    best=-1
    for epoch in range(epochs):
        rng.shuffle(order)
        start=time.perf_counter()
        model.train()
        for step,idx in enumerate(batches(order,batch)):
            opt.zero_grad(set_to_none=True)
            z,y=forward(train_data,idx)
            loss=torch.nn.functional.cross_entropy(z,y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            opt.step()
            schedule.step()
            if step%100==0:
                print('epoch',epoch+1,'step',step,'loss',round(loss.item(),4),flush=True)
        result=validate()
        result.update(epoch=epoch+1,seconds=time.perf_counter()-start)
        write(out/f'epoch-{epoch+1}.json',result)
        if result['balanced_macro_f1']>best:
            best=result['balanced_macro_f1']
            write(out/'val.json',result)
            save_file({k:v.detach().cpu().contiguous() for k,v in model.state_dict().items()},out/'model.safetensors')
        print('best balanced macro F1',best,flush=True)
if __name__=='__main__':
    main()
