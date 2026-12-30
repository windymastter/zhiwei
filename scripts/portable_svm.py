"""CPU-only inference for exported linear SVMs. No pickle or model downloads."""
from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import struct

STORE = Path(__file__).resolve().parents[1] / "portable"
ENTRY = struct.Struct("<12sdd")
NAMES = {"ai-svm-mix": "TF-IDF + SVM · 混合训练", "ai-svm-42": "TF-IDF + SVM · HC3",
         "rumor-svm-42": "TF-IDF + SVM · CED"}


def fingerprint(gram):
    return hashlib.blake2s(gram.encode("utf8"), digest_size=12).digest()


def file(name):
    return STORE / (name + ".svm.gz")


def metadata(name):
    with gzip.open(file(name), "rb") as f:
        return json.loads(f.readline(4096))


@lru_cache(maxsize=3)
def load(name):
    with gzip.open(file(name), "rb") as f:
        meta = json.loads(f.readline(4096))
        weights = {key: (idf, coefficient) for key, idf, coefficient in ENTRY.iter_unpack(f.read())}
    if meta["format"] != 1 or len(weights) != meta["size"]:
        raise ValueError("轻量模型数据损坏，请重新解压完整发行包。")

    def margin(text):
        text = re.sub(r"\s\s+", " ", text[:256].lower())
        counts = Counter(text[i:i+n] for n in (2, 3, 4) for i in range(len(text)-n+1))
        norm = dot = 0.0
        for gram, count in counts.items():
            pair = weights.get(fingerprint(gram))
            if pair is not None:
                idf, coef = pair
                value = (1 + math.log(count)) * idf
                norm += value * value
                dot += value * coef
        return meta["bias"] + (dot / math.sqrt(norm) if norm else 0.0)

    return lambda texts: [margin(s) for s in texts], 256, meta["threshold"]
