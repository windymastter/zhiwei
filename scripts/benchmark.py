"""Evaluate frozen runs on the prespecified holdouts. Never optimize on test data."""
import argparse
import hashlib
import json
import gc
from pathlib import Path
from types import SimpleNamespace
import joblib
import numpy as np
from run import ROOT, records, neural, score, write, DEVICE, BF16, QWEN, torch
from safetensors.torch import load_file

def external(task):
    if task=='rumor':
        return 'external_news', records(task,'external_news')
    path=ROOT/'data/external_ai.jsonl'
    if not path.exists():
        path=ROOT/'data/ready/ai_extra/test.jsonl'
    data=path.read_bytes()
    assert hashlib.sha256(data).hexdigest()==json.loads((ROOT/'reports/assets.json').read_text())['data/ready/ai_extra/test.jsonl']
    return 'extra_test',[json.loads(row) for row in data.splitlines()]

def load_run(out):
    cfg=json.loads((out/'config.json').read_text(encoding='utf8'))
    args=SimpleNamespace(**cfg)
    if args.model=='svm':
        svm=joblib.load(out/'model.joblib')
        return args,lambda texts: svm.decision_function(texts)
    # Non-LoRA checkpoints already contain the whole encoder.
    args.restore_full=True
    m,f=neural(args,[],cfg)
    if args.model in QWEN:
        from peft import set_peft_model_state_dict, get_peft_model_state_dict
        adapter=load_file(out/'adapter/adapter_model.safetensors')
        # PEFT rewrites classifier keys in the input mapping during loading.
        set_peft_model_state_dict(m,dict(adapter))
        restored=get_peft_model_state_dict(m,save_embedding_layers=False)
        assert set(adapter)==set(restored)
        assert all(torch.equal(v,restored[k].cpu()) for k,v in adapter.items())
        print('Adapter verified',args.model,flush=True)
    else:
        m.load_state_dict(load_file(out/'model.safetensors',device=DEVICE),assign=True)
    m.eval()
    @torch.inference_mode()
    def margin(texts):
        with torch.autocast(device_type=DEVICE,dtype=torch.bfloat16,enabled=BF16):
            z=f(texts).float()
        return (z[:,1]-z[:,0]).cpu().numpy()
    return args,margin

def choose_threshold(y,values):
    # Fit a single cutoff on validation margins only. Prefer zero on a close tie.
    from sklearn.metrics import f1_score
    default=f1_score(y,values>0,average='macro')
    thresholds=np.unique(np.quantile(values,np.linspace(.1,.9,161)))
    candidates=[(f1_score(y,values>v,average='macro'),-abs(v),v) for v in thresholds]
    best,_,value=max(candidates)
    if best-default<.002:
        return {'threshold':0.,'baseline':default,'val_macro_f1':default}
    return {'threshold':float(value),'baseline':default,'val_macro_f1':best}

def evaluate(out):
    a,predict=load_run(out)
    size={'qwen15':48,'qwen05':64,'textcnn':256,'svm':1024}.get(a.model,96)
    print(out.name,flush=True)
    validation=records(a.task,'val')
    if hasattr(a,'training_data'):
        validation+=records('ai_extra','val')
    for name,rows in [('val',validation),('test',records(a.task,'test')),external(a.task)]:
        idx=sorted(range(len(rows)),key=lambda i:len(rows[i]['text']))
        margins=np.empty(len(rows))
        for i in range(0,len(idx),size):
            at=idx[i:i+size]
            margins[at]=predict([rows[j]['text'][:a.length] for j in at])
        assert np.isfinite(margins).all()
        if name=='val':
            decision=choose_threshold([r['label'] for r in rows],margins)
            write(out/'decision.json',decision)
            print('Validation cutoff',decision,flush=True)
            continue
        y=(margins>0).astype(int).tolist()
        report=score(rows,y)
        adjusted=(margins>decision['threshold']).astype(int).tolist()
        report['validation_cutoff']=score(rows,adjusted) if decision['threshold'] else dict(report)
        report.update(dataset=name,model=a.model,task=a.task,precision='bf16' if BF16 and a.model!='svm' else 'native')
        write(out/(name+'.json'),report)
        write(out/(name+'-predictions.json'),[dict(id=r['id'],label=r['label'],prediction=v,margin=float(s)) for r,v,s in zip(rows,y,margins)])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('runs',nargs='+')
    for run in p.parse_args().runs:
        out=ROOT/'runs'/run
        assert (out/'val.json').exists()
        evaluate(out)
        gc.collect()
        torch.cuda.empty_cache()
