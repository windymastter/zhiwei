"""Out-of-domain evaluation. Train and tune without any groups from the target domain."""
from train_news import OUT, claim_rows, records, fit_claims, groups, score
from news_risk import features, lead, predict
import json
import numpy as np


def main():
    rows = claim_rows(records('rumor', 'external_news'), records('rumor', 'test'))
    texts = [lead(row['claim']) for row in rows]
    domains = np.array([row['domain'] for row in rows])
    y = np.array([int(row['label']) for row in rows])
    with np.load(OUT / 'split.npz', allow_pickle=False) as split:
        train, val, test, g = (split[k] for k in ('train', 'val', 'test', 'groups'))
    assert np.array_equal(g, groups(rows)), 'Run train_news first to rebuild event groups'
    assert not set(g[train]) & set(g[val])
    x, s = features(texts)
    report = {}
    decisions = np.full(len(rows), -1)
    for name in sorted(set(domains)):
        target = domains == name
        allowed = ~np.isin(g, g[target])
        tr = train[allowed[train]]
        va = val[allowed[val]]
        te = test[target[test]]
        assert not set(g[np.r_[tr, va]]) & set(g[target])
        p, reg, _, _ = fit_claims(x, s, y, tr, va)
        decisions[te] = predict([texts[i] for i in te], p) > p['cut']
        report[name] = dict(train=len(tr), val=len(va), threshold=p['cut'], C=reg,
                            **score(y[te], decisions[te]))
        print(name, len(te), report[name]['macro_f1'], flush=True)
    assert (decisions[test] >= 0).all()
    report['pooled'] = score(y[test], decisions[test])
    print(report['pooled'])
    (OUT / 'held-out-domains.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
