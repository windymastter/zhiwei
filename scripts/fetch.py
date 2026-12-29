"""Download public inputs. Existing complete assets are reused."""
from pathlib import Path
import concurrent.futures as cf
import hashlib
import zipfile
import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = 'hfl/chinese-roberta-wwm-ext'
DEMO = 'Hello-SimpleAI/chatgpt-detector-roberta-chinese'
ASSETS = {
    'data/raw/hc3.jsonl': (['https://www.modelscope.cn/api/v1/datasets/simpleai/HC3-Chinese/repo?Revision=master&FilePath=all.jsonl',
                            'https://huggingface.co/datasets/Hello-SimpleAI/HC3-Chinese/resolve/main/all.jsonl'],
                           '425e7071bbd5dd88efd85d51e28a5adec9c72e04d96c52d194bdfb95fef00b0d'),
    'data/raw/ced.zip': (['https://codeload.github.com/thunlp/Chinese_Rumor_Dataset/zip/refs/heads/master'], None),
    'data/raw/crossfake.zip': (['https://codeload.github.com/YingtongDou/CrossFake/zip/refs/heads/main'], None),
}
for model, digest in [(BASE,'1ded5a5a1c7841dee6e47942f7b5bf2bcf6f73ff19197580f852f7f638f86b35'),
                      (DEMO,'cc8297fa2d19c4f5b43bbaa43ab15149e84670f064912a5ba04103c310ff5bf6')]:
    files = 'pytorch_model.bin config.json vocab.txt tokenizer.json tokenizer_config.json special_tokens_map.json README.md'.split()
    if model == BASE:
        files.append('added_tokens.json')
    for name in files:
        urls = [f'https://{host}/{model}/resolve/main/{name}' for host in ['huggingface.co','hf-mirror.com']]
        ASSETS['models/'+model.split('/')[-1]+'/'+name] = (urls, digest if name.endswith('.bin') else None)

def fetch(item):
    name,(urls,digest) = item
    dst = ROOT / name
    dst.parent.mkdir(exist_ok=True, parents=True)
    if dst.is_file() and (not digest or hashlib.sha256(dst.read_bytes()).hexdigest()==digest):
        return
    temp = dst.with_suffix(dst.suffix+'.part')
    for url in urls*2:
        try:
            with requests.get(url,stream=True,timeout=(10,60)) as res:
                res.raise_for_status()
                sha = hashlib.sha256()
                with temp.open('wb') as out:
                    for block in res.iter_content(256*1024):
                        sha.update(block)
                        out.write(block)
            if digest and sha.hexdigest()!=digest:
                raise ValueError('SHA256 mismatch')
            if name.endswith('.zip') and not zipfile.is_zipfile(temp):
                raise ValueError('Invalid archive')
            if name.endswith('.json'):
                import json
                json.loads(temp.read_bytes())
            temp.replace(dst)
            print('OK', name,dst.stat().st_size,sha.hexdigest(),flush=True)
            return
        except Exception as e:
            print('retry', name,type(e).__name__,flush=True)
    raise RuntimeError(name)

if __name__=='__main__':
    with cf.ThreadPoolExecutor(8) as pool:
        list(pool.map(fetch,ASSETS.items()))
