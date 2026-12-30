"""Local CC BY 4.0 TrendFact derivative: compact claim record and evidence reference."""
from urllib.parse import urlsplit
import json
from train_news import OUT,read_data,evidence
from factcheck import safe_url
from fact_sync import clean

def main():
    rows=[]
    for row in read_data():
        refs=[e.get('url','').strip() for e in evidence(row) if safe_url(e.get('url','').strip())]
        refs.sort(key=lambda u:not u.startswith('https://'))
        if not refs:continue
        claim=clean(row['claim'])
        snippet=clean(row.get('explanation') or '')
        if not snippet:continue
        rows.append(dict(url=refs[0],claim=claim,title=claim,kind='archive',
                         stance=['support','refute','unknown'][int(row['label'])],
                         source='TrendFact · '+urlsplit(refs[0]).hostname,
                         date=str(row.get('date') or '')[:10],snippet=snippet[:140]))
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'archive.json').write_text(json.dumps(dict(rows=rows,
        credit='Zhang et al. (2026), TrendFact, CC BY 4.0. Claims, labels and abridged explanations. https://huggingface.co/datasets/zxc123cc/TrendFact'),ensure_ascii=False),encoding='utf8')
    print(len(rows),'reference-linked claims')
if __name__=='__main__':main()
