"""Summarize validation-selected checkpoints and fixed binary test predictions."""
from pathlib import Path
import csv
import json
import sys
import zipfile

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
runs=root/'runs'
def read(p):
    return json.loads(p.read_text(encoding='utf8'))
def pct(v):
    return f'{100*v:.2f}%'
def metric(d):
    return d['macro avg']['f1-score']
items=[]
for path in sorted(runs.glob('*-42')):
    cfg=read(path/'config.json')
    val=read(path/'val.json')
    threshold=read(path/'decision.json')
    test=read(path/'test.json')
    external=read(path/('extra_test.json' if cfg['task']=='ai' else 'external_news.json'))
    pred=test['validation_cutoff']
    neg=pred['confusion'][0]
    pos=pred['confusion'][1]
    assert sum(neg)+sum(pos)==(5738 if cfg['task']=='ai' else 485)
    assert sum(map(sum,external['confusion']))==(2857 if cfg['task']=='ai' else 178)
    with (path/'test-predictions.json').open(encoding='utf8') as f:
        cases=json.load(f)
    cm=[[0,0],[0,0]]
    for r in cases:
        cm[r['label']][int(r['margin']>threshold['threshold'])]+=1
    assert cm==pred['confusion']
    items.append([path.name,val.get('epoch',1),pct(threshold['baseline']),pct(metric(test)),
                  pct(metric(pred)),pct(metric(external['validation_cutoff'])),pct(pred['1']['precision']),
                  pct(pred['1']['recall']),pct(neg[1]/sum(neg)),neg[1],pos[0],round(threshold['threshold'],6),
                  pct(metric(external)),cfg['batch'] if cfg['model']!='svm' else '—'])
headers=['实验目录','选中轮次','验证集默认 F1','主测试默认 F1','主测试调阈值 F1','扩展集调阈值 F1','正类精确率','正类召回率','误报率','误报数','漏报数','分差阈值','扩展集默认 F1','批大小']
extra={r['id']:r for r in map(json.loads,(root/'data/ready/ai_extra/test.jsonl').read_text(encoding='utf8').splitlines())}
with (root/'source-breakdown.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['实验目录','来源','类别','标签','实际条数','预测为正类条数','正类预测比例','含义'])
    for path in sorted(runs.glob('ai-*-42')):
        cutoff=read(path/'decision.json')['threshold']
        groups={}
        for row in read(path/'extra_test-predictions.json'):
            r=extra[row['id']]
            group=(r['source'],r['category'],r['label'])
            groups.setdefault(group,[]).append(row['margin']>cutoff)
        for group,values in sorted(groups.items()):
            writer.writerow([path.name,*group,len(values),sum(values),pct(sum(values)/len(values)),
                             '召回率' if group[-1] else '人工误报率'])
with (root/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(headers)
    writer.writerows(items)
def table(rows):
    return '\n'.join('| '+' | '.join(map(str,r[:9]))+' |' for r in [headers,['---']*9,*rows])
lines=['# 中文文本检测 · 首轮训练记录','',
       '所有 F1 均为 Macro-F1。默认按两类原始得分高低判断，另用验证集调整两类分数之差的阈值。调阈值列展示固定阈值后的表现。正类精确率、召回率、误报率均对应调整后的主测试集。数据清单、阈值、逐条结果和完整混淆矩阵见各实验目录。','',
       '## AI 文本识别','',
       '主测试集为 HC3 中文回答 5,738 条。扩展集为多个生成器、人工文本与混写样本共 2,857 条。主实验使用 HC3 训练集 27,312 条；混合实验加入扩展库训练集 20,839 条，训练与评估均不使用来源字段。','',
       table([r for r in items if r[0].startswith('ai-') and 'mixed' not in r[0]]),'',
       '### 追加的混合训练','',
       '看到基础模型跨来源表现下降后增加该实验。混合版按两套验证集 Macro-F1 的等权平均选择轮次，再用合并验证集选阈值。扩展测试集对混合版属于同来源留出评估，不能解释为对未知生成器的泛化能力。应再用独立新样本验证。','',
       table([r for r in items if 'mixed' in r[0]]),'',
       '## 微博谣言风险','',
       '主训练集为 2,307 条微博，测试集共 485 条。扩展集为 178 条 CrossFake 中文新闻，仅覆盖新冠主题。结果只衡量与语料标签的匹配程度，无法直接验证事实。','',
       table([r for r in items if r[0].startswith('rumor-')]),'',
       '## 复现实验','',
       '环境为 RTX PRO 6000 Blackwell、Python 3.12.3、PyTorch 2.8.0+cu128、Transformers 4.53.3、PEFT 0.16.0。随机种子 42，最多 256 字并限制分词后长度，测试阶段神经网络使用 BF16 自动混合精度。不同批次、精度和设备可能造成小幅差异。','',
       '1. 在项目目录运行 scripts/run.py 的 train 模式训练 SVM、TextCNN、RoBERTa 或融合模型。任务、批量、轮次和学习率见各自 config.json。不同模型的训练预算不同，本轮仅一个种子。','2. Qwen 采用 scripts/fast_lora.py，秩 8，alpha 16，训练 q_proj、v_proj 及分类头。适配器需与本项目对应的 Qwen 基础权重一起加载。混合模型用 scripts/mix_train.py。','3. 评估采用 scripts/benchmark.py 加实验目录名，以验证集选阈值，默认阈值为 0。只有验证集 Macro-F1 改善至少 0.002 才调整。scripts/run.py 的 eval 模式只评估默认阈值，请另存结果以免覆盖这份对照记录。','4. 实验保存在平台 /root/autodl-tmp/text-detection/runs 下。各目录内的 val.json 是训练时选中轮次的验证表现，decision.json 是重新加载后评估精度下的验证结果。test.json 和扩展评估文件同时保留默认和调阈值两套指标。','']
lines+=['## 适用范围','',
        '扩展测试集的 1,089 条人工样本中有 1,040 条来自 THUCNews，来源和标签高度相关。高分可能包含题材和格式提示，不能直接迁移至自由写作或其他平台。分来源误报率和召回率见 source-breakdown.csv。新闻事实核查需结合原始证据。','']
(root/'训练结果.md').write_text('\n'.join(lines).replace('；','。'),encoding='utf8')
print('\n'.join(str(row[:9]) for row in items))
if (root/'reports').exists():
    with zipfile.ZipFile(root/'reports/records.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in [root/'训练结果.md',root/'results.csv',root/'source-breakdown.csv',*runs.rglob('*'),*root.glob('reports/*log'),*root.glob('scripts/*.py')]:
            if p.is_file() and (p.name!='model.safetensors' or 'textcnn' in p.parent.name) and 'eval-qr.log'!=p.name:
                z.write(p,p.relative_to(root))
