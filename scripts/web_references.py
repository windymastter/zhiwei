"""Build descriptive baselines from the training split only. No original texts are exported."""
import json
from statistics import median

from workbench import ROOT, features


def reference(sources):
    groups = [[], []]
    for source in sources:
        with (ROOT / "data/ready" / source / "train.jsonl").open(encoding="utf8") as f:
            for line in f:
                row = json.loads(line)
                assert row["split"] == "train"
                groups[int(row["label"])].append(features(row["text"]))
    return [
        {"n": len(rows), **{key: round(median(r[key] for r in rows), 1) for key in rows[0]}}
        for rows in groups
    ]


if __name__ == "__main__":
    data = {"ai": reference(["ai", "ai_extra"]), "rumor": reference(["rumor"])}
    (ROOT / "web/src/references.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
