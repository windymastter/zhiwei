"""Rebuild portable models from the project's prepared, non-public training splits."""
import gzip
import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.metrics import f1_score, precision_score, recall_score
from run import records
from benchmark import choose_threshold
import portable_svm as svm


def build(name):
    task = name.split("-")[0]
    other = "ai_extra" if task == "ai" else "rumor"
    def split(part):
        rows = records(other if part == "external" else task,
                       ("test" if task == "ai" else "external_news") if part == "external" else part)
        if name == "ai-svm-mix" and part in ("train", "val"):
            rows += records(other, part)
        return [r["text"][:256] for r in rows], [r["label"] for r in rows]
    x, y = split("train")
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2,4), max_features=200000, sublinear_tf=True)
    model = LinearSVC(random_state=42).fit(vec.fit_transform(x), y)
    x, y = split("val")
    cut = choose_threshold(y, model.decision_function(vec.transform(x)))["threshold"]
    meta = dict(format=1, threshold=cut, bias=model.intercept_[0], size=len(vec.vocabulary_))
    tests = []
    for part in ("test", "external"):
        x, y = split(part)
        margin = model.decision_function(vec.transform(x))
        positive = margin > cut
        meta[part] = float(f1_score(y,positive,average="macro"))
        if part == "test":
            meta.update(precision=float(precision_score(y,positive)),recall=float(recall_score(y,positive)))
        tests.append((x,margin))
    svm.STORE.mkdir(exist_ok=True)
    with gzip.GzipFile(filename=str(svm.file(name)),mode="wb",mtime=0) as out:
        out.write((json.dumps(meta)+"\n").encode())
        idf = vec.idf_
        for gram,i in sorted(vec.vocabulary_.items()):
            out.write(svm.ENTRY.pack(svm.fingerprint(gram),idf[i],model.coef_[0,i]))
    fn,_,threshold = svm.load(name)
    for x,original in tests:
        actual = np.array(fn(x))
        np.testing.assert_allclose(original,actual,atol=1e-9,rtol=0)
        np.testing.assert_array_equal(original>cut,actual>threshold)
    print(name,meta,"verified",sum(len(x) for x,_ in tests),flush=True)
    svm.load.cache_clear()


if __name__ == "__main__":
    for name in svm.NAMES:
        build(name)
