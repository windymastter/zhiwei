"""Refresh fixed public feeds without receiving or sending user text. Standard library only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler

PI='https://www.piyao.org.cn/'
XH='https://www.news.cn/'
FEEDS={'daily':PI+'jrpy/index.htm','piyao':PI,'xinhua':XH}
PATH=Path(__file__).resolve().parents[1]/'data/facts/live.json'
DATE=re.compile(r'/(20\d{2})(\d{2})(\d{2})/[a-f0-9]{32}/c\.html$')
QUOTE=re.compile(r'^(?:网传|网络传言|消息称)?[“「"]([^”」"]{5,100})[”」"](?:系谣言|不实|是谣言|系虚假消息|为谣言|系假消息|是假的)[。！! ]*$')

def clean(text):
    return re.sub(r'\s+',' ',text).strip()

def source_url(url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.netloc in ('www.piyao.org.cn','www.news.cn') and DATE.search(u.path)
    except ValueError:
        return None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def fetch(url):
    if url not in FEEDS.values() and not (url.startswith(PI) and source_url(url)):
        raise ValueError('Unknown source')
    req=Request(url,headers={'User-Agent':'Zhiwei-Research/1.0 (public headlines)'})
    with build_opener(NoRedirect).open(req,timeout=5) as r:
        if r.status!=200:raise ValueError('Unexpected status')
        raw=r.read(1500001)
        if len(raw)>1500000:raise ValueError('Too large')
        return raw.decode('utf8',errors='replace')

class Page(HTMLParser):
    def __init__(self,html):
        super().__init__()
        self.link=None
        self.p=None
        self.links=[]
        self.paras=[]
        self.feed(html)
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.link=(dict(attrs).get('href') or '',[])
        if tag=='p':self.p=[]
    def handle_data(self,text):
        if self.link:self.link[1].append(text)
        if self.p is not None:self.p.append(text)
    def handle_endtag(self,tag):
        if tag=='a' and self.link:
            self.links.append((self.link[0],clean(''.join(self.link[1]))))
            self.link=None
        if tag=='p' and self.p is not None:
            self.paras.append(clean(''.join(self.p)))
            self.p=None

def item(url,title,detail=''):
    date=source_url(url)
    if not date or not 7<=len(title)<=150:return
    title=re.sub(r'（20\d\d·\d{1,2}·\d{1,2}）$','',title).strip()
    match=QUOTE.fullmatch(title) if url.startswith(PI) else None
    return dict(url=url,title=title,claim=match[1] if match else title,
                stance='refute' if match else 'related',date='-'.join(date.groups()),
                source='中国互联网联合辟谣平台' if url.startswith(PI) else '新华网',
                kind='live',snippet=detail[:145])

def headlines(name):
    base=FEEDS[name]
    rows=[]
    for rel,title in Page(fetch(base)).links:
        url=urljoin(base,rel).split('?')[0].split('#')[0]
        if not url.startswith(PI if name!='xinhua' else XH):continue
        row=item(url,title)
        if row:rows.append(row)
    if not rows:raise ValueError('No headlines')
    return rows[:250]

def details(url):
    page=Page(fetch(url))
    rows=[]
    lines=[x for x in page.paras if x]
    for n,line in enumerate(lines):
        m=re.match(r'^辟\s*谣\s*(.{5,130})$',line)
        if not m:continue
        detail=''
        for desc in lines[n+1:n+4]:
            if re.match(r'^辟\s*谣',desc):break
            if desc.startswith('详情'):
                detail=re.sub(r'^详情[：: ]*','',desc)
                break
        row=item(url,m[1],detail)
        if row:rows.append(row)
    return rows

def read(path=PATH):
    try:
        return json.loads(path.read_text(encoding='utf8'))
    except (OSError,ValueError):return {}

def refresh(path=PATH):
    before=read(path)
    now=int(time.time())
    times=before.get('sources',{})
    entries=before.get('rows',[])
    failed=[]
    daily=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        todo={k:pool.submit(headlines,k) for k in FEEDS}
        for name,future in todo.items():
            try:
                rows=future.result()
                if name=='daily':daily=rows
                entries.extend(rows)
                times[name]=now
            except Exception as e:
                failed.append(name+'-'+type(e).__name__)
        known={r['url'] for r in entries if r.get('snippet')}
        detail_urls=list(dict.fromkeys(r['url'] for r in daily if r['url'] not in known))
        work=[pool.submit(details,url) for url in detail_urls[:6]]
        for f in work:
            try:entries.extend(f.result())
            except Exception:pass
    unique={}
    for r in entries:
        k=(r['url'],r['claim'])
        if k not in unique or r.get('snippet'):unique[k]=r
    latest=sorted(unique.values(),key=lambda r:r['date'],reverse=True)[:4000]
    data=dict(attempt=now,sources=times,rows=latest,failed=failed)
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False,encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False)
    temp=Path(f.name)
    if os.name!='nt':temp.chmod(0o644)
    temp.replace(path)
    return data

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=PATH)
    result=refresh(parser.parse_args().output)
    print(datetime.now(timezone.utc).isoformat(),len(result['rows']),result['failed'])
    if len(result['failed'])==len(FEEDS):raise SystemExit(1)
