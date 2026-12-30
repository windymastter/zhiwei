"""Shared frozen encoder and a trainable gate over style and semantic features."""
import math
import json
from functools import lru_cache
import re
from collections import Counter
import numpy as np
import torch
from torch import nn

BASES = {'ai': 'ai-mixed-42', 'rumor': 'rumor-roberta-42'}
FEATURES = ('log_length','sentences','mean_length','std_length','max_length','type_ratio',
            'bigram_diversity','trigram_repeat','entropy','punct','digit','latin','han',
            'newline','question','exclaim','quoted','link','hashtag','first_person',
            'connective','uncertainty','source','parallel_openings')

def style(text):
    n = max(len(text), 1)
    sizes = [s.strip() for s in re.split(r'[。！？!?\n]+',text) if s.strip()] or ['']
    lens = [len(s) for s in sizes]
    chars = Counter(text)
    freq = [v/n for v in chars.values()]
    def distinct(k):
        return len({text[i:i+k] for i in range(n-k+1)}) / max(1,n-k+1)
    def ratio(pattern):
        return len(re.findall(pattern, text)) / n
    return [math.log1p(n),len(lens),sum(lens)/len(lens),float(np.std(lens)),max(lens),
            len(chars)/n,distinct(2),1-distinct(3),-sum(p*math.log(p) for p in freq),
            ratio(r'[^\w\s]'),ratio(r'\d'),ratio('[A-Za-z]'),ratio('[一-龥]'),
            ratio('\n'),ratio('[?？]'),ratio('[!！]'),ratio('[“”「」《》]'),
            ratio(r'https?://|\[URL\]'),ratio('#'),ratio('我|咱'),
            ratio('首先|其次|此外|因此|总之|综上|然而|最后|同时'),
            ratio('疑似|可能|据说|传言|或许|听说'),ratio('来源|记者|报道|发布|通报|声明'),
            1-len({s[:2] for s in sizes})/len(sizes)]

class GatedHead(nn.Module):
    def __init__(self):
        super().__init__()
        self.semantic = nn.Sequential(nn.LayerNorm(768),nn.Linear(768,64),nn.GELU())
        self.style = nn.Sequential(nn.Linear(len(FEATURES),64),nn.GELU())
        self.gate = nn.Linear(128,64)
        self.classify = nn.Sequential(nn.Dropout(.25),nn.Linear(64,1))

    def forward(self, hidden, stats):
        a,b = self.semantic(hidden),self.style(stats)
        g = torch.sigmoid(self.gate(torch.cat((a,b),1)))
        return self.classify(a*g + b*(1-g)).flatten()

def encoder(task):
    from detect_trained import load
    return load(BASES[task])[0].encode

def probabilities(logits, scale, bias):
    return 1/(1+np.exp(-np.clip(logits*np.asarray(scale)+np.asarray(bias),-40,40)))

def ensemble(logits, cfg):
    p = probabilities(logits,cfg['scale'],cfg['bias'])
    return p @ np.asarray(cfg['weights'])

@lru_cache(maxsize=2)
def bundle(task):
    from safetensors.torch import load_file
    from detect_trained import RESEARCH,EXPERIMENT
    folder=RESEARCH/task
    cfg=json.loads((folder/'config.json').read_text(encoding='utf8'))
    if list(FEATURES)!=cfg['features'] or cfg['base']!=BASES[task]:
        raise ValueError("Mismatched encoder or feature schema")
    params=load_file(folder/'gate.safetensors')
    heads=nn.ModuleList(GatedHead() for _ in cfg['runs'])
    heads.load_state_dict(params,strict=True)
    heads.eval()
    cnn=None
    if cfg['weights'][1]>1e-10:
        from benchmark import load_run
        _,cnn=load_run(EXPERIMENT/f'{task}-textcnn-42')
    return cfg,heads,encoder(task),cnn

def load_predictor(task,kind):
    cfg,heads,encode,cnn=bundle(task)
    @torch.inference_mode()
    def predict(texts):
        z,x=encode(texts)
        s=np.asarray([style(t) for t in texts],dtype=np.float32)
        a=np.clip((s-cfg['mean'])/cfg['std'],-5,5).astype('float32')
        hidden,stats=torch.from_numpy(x),torch.from_numpy(a)
        gate=torch.stack([head(hidden,stats) for head in heads]).mean(0).numpy()
        if kind=='gate':
            return gate
        c=cnn(texts) if cnn is not None else np.zeros(len(texts))
        p=np.clip(ensemble(np.column_stack((z,c,gate)),cfg),1e-10,1-1e-10)
        return np.log(p)-np.log1p(-p)
    cut=cfg['gate_cutoff' if kind=='gate' else 'cutoff']
    return predict,256,math.log(cut/(1-cut))
