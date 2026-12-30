"""Train on the existing local checkpoints and fixed splits. Never tune on a test split."""
import argparse, json, time, copy
import numpy as np
import torch
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.metrics import confusion_matrix, classification_report
from sklearn.linear_model import LogisticRegression
from safetensors.torch import save_file
from encode_fusion import CACHE, rows_for, digest
from run import ROOT
from fusion_model import GatedHead, FEATURES, BASES, probabilities, ensemble
from detect_trained import EXPERIMENT

OUT=ROOT/'experiments/local-gated'
SEEDS=(42,71,103)

def data(name,split):
    with np.load(CACHE/f'{name}-{split}.npz') as z:
        assert z['digest'].item()==digest(rows_for(name,split))
        assert list(z['features'])==list(FEATURES)
        return [z[k] for k in ('x','s','z','y')]

def merge(parts):
    return [np.concatenate(seq) for seq in zip(*parts)]

def normalized(s, cfg):
    return np.clip((s-np.asarray(cfg['mean']))/cfg['std'],-5,5).astype('float32')

def equal_sources(parts):
    return np.concatenate([np.full(len(t[-1]),1/(len(parts)*len(t[-1]))) for t in parts])

def fit_head(seed,tr,va,w,device,cfg):
    torch.manual_seed(seed)
    model=GatedHead().to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=.0015,weight_decay=.02)
    def tensors(part):
        x,s,_,y=part
        return [torch.as_tensor(a,dtype=torch.float32,device=device) for a in (x,normalized(s,cfg),y)]
    x,s,y=tensors(tr)
    xv,sv,yv=tensors(va)
    weights=torch.as_tensor(w,dtype=torch.float32,device=device)
    best=float('inf')
    history=[]
    started=time.perf_counter()
    for ep in range(1,13):
        model.train()
        for idx in torch.randperm(len(y),device=device).split(256):
            loss=torch.nn.functional.binary_cross_entropy_with_logits(model(x[idx],s[idx]),y[idx])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            val=float(torch.sum(weights*torch.nn.functional.binary_cross_entropy_with_logits(
                model(xv,sv),yv,reduction='none')))
        history.append(val)
        if val < best:
            state=copy.deepcopy(model.state_dict())
            best,selected=val,ep
        if ep-selected>=3: break
    model.load_state_dict(state)
    print(seed,'best epoch',selected,'val loss',round(best,5),flush=True)
    return model.cpu().eval(),dict(seed=seed,epoch=selected,validation_loss=history,seconds=time.perf_counter()-started)

def calibrate(logits,y,w):
    scales,bias=[],[]
    for col in logits.T:
        fit=LogisticRegression(C=1,max_iter=500).fit(col[:,None],y,sample_weight=w*len(y))
        scales.append(float(fit.coef_[0,0]))
        bias.append(float(fit.intercept_[0]))
    p=probabilities(logits,scales,bias)
    def objective(a):
        q=np.clip(p@a,1e-9,1-1e-9)
        return -np.sum(w*(y*np.log(q)+(1-y)*np.log1p(-q)))+.001*sum(a*a)
    solution=minimize(objective,[1/3]*3,method='SLSQP',bounds=[(0,1)]*3,
                      constraints={'type':'eq','fun':lambda a: a.sum()-1},tol=1e-10)
    if not solution.success: raise RuntimeError(solution.message)
    weights=np.clip(solution.x,0,1)
    return dict(scale=scales,bias=bias,weights=(weights/weights.sum()).tolist())

def select_cutoff(y,p,w):
    order=np.argsort(p)
    p,y,w=p[order],y[order],w[order]
    pos=np.cumsum(y*w)
    neg=np.cumsum((1-y)*w)
    tp,tn=pos[-1]-pos,neg
    err=pos+neg[-1]-neg
    f=tp/(2*tp+err)+tn/(2*tn+err)
    choices=np.linspace(.05,.95,181)
    i=np.searchsorted(p,choices,side='right')-1
    scores=f[i]
    return float(choices[np.argmin(np.where(scores>=scores.max()-.0005,abs(choices-.5),2))])

def metrics(y,pred):
    r=classification_report(y,pred,output_dict=True,zero_division=0)
    r['confusion']=confusion_matrix(y,pred,labels=[0,1]).tolist()
    return r

@torch.no_grad()
def logits(part,heads,cfg):
    x,s,z,_=part
    h=torch.from_numpy(x)
    a=torch.from_numpy(normalized(s,cfg))
    return np.column_stack([z,np.mean([m(h,a).numpy() for m in heads],axis=0)])

def train(task):
    dest=OUT/task
    dest.mkdir(exist_ok=True,parents=True)
    names=[task,('ai_extra' if task=='ai' else 'checked')]
    tr=merge([data(d,'train') for d in names])
    vparts=[data(d,'val') for d in names]
    va=merge(vparts)
    w=equal_sources(vparts)
    cfg=dict(base=BASES[task],features=FEATURES,mean=tr[1].mean(0).tolist(),
             std=tr[1].std(0).clip(min=1e-5).tolist(),components=['roberta','textcnn','gate'],
             datasets=names,n_train=len(tr[-1]),n_val=len(va[-1]))
    device='cuda' if torch.cuda.is_available() else 'cpu'
    heads,history=zip(*(fit_head(seed,tr,va,w,device,cfg) for seed in SEEDS))
    cfg['runs']=history
    vl=logits(va,heads,cfg)
    cfg.update(calibrate(vl,va[-1],w))
    cfg['cutoff']=select_cutoff(va[-1],ensemble(vl,cfg),w)
    cfg['gate_cutoff']=select_cutoff(va[-1],expit(vl[:,2]),w)
    basecut=json.loads((EXPERIMENT/BASES[task]/'decision.json').read_text())['threshold']
    print(task,cfg['weights'],cfg['cutoff'],flush=True)
    save_file({f'{i}.{k}':v.contiguous() for i,m in enumerate(heads) for k,v in m.state_dict().items()},
              dest/'gate.safetensors')
    (dest/'config.json').write_text(json.dumps(cfg,indent=2),encoding='utf8')
    results={}
    tests=[(n,'test') for n in names]
    if task=='rumor': tests.append(('rumor','external_news'))
    for n,split in tests:
        part=data(n,split)
        z=logits(part,heads,cfg)
        y=part[-1]
        scores=ensemble(z,cfg)
        gate=expit(z[:,2])
        reports={k:metrics(y,pred) for k,pred in [('original',z[:,0]>basecut),
                 ('gate',gate>cfg['gate_cutoff']),('weighted',scores>cfg['cutoff'])]}
        label=split if n==task else n
        results[label]=reports
        np.savez(dest/f'{label}.npz',y=y,scores=scores,gate=gate,base=z[:,0])
        print(label,[(k,round(r['macro avg']['f1-score'],5),r['confusion']) for k,r in reports.items()],flush=True)
    (dest/'results.json').write_text(json.dumps(results,indent=2),encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('task',choices=BASES)
    torch.set_num_threads(3)
    train(parser.parse_args().task)
