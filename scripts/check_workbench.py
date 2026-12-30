"""Integration checks for the running local service. Use --all for all model weights."""
import sys
import requests

client = requests.Session()
client.trust_env = False
url = "http://127.0.0.1:8765"
sample = "🌸昨天下班后路过旧书店，我花了八元钱买了本散文集。\n回家时下起了小雨，书页里还夹着一张电影票。"


def post(endpoint="analyze", status=200, **args):
    r = client.post(f"{url}/api/{endpoint}", json=args, timeout=240)
    assert r.status_code == status, (r.status_code, r.text[:150])
    return r.json()


def check():
    assert client.get(url, timeout=5).ok
    catalog = client.get(url + "/api/status", timeout=5).json()
    assert catalog["service"] == "zhiwei"
    for bad in ["", "。！？", "字" * (catalog["limit"] + 1)]:
        post(text=bad, status=422)
    post("compare", model="unknown", text=sample, status=422)
    post(mode="other", text=sample, status=422)
    for mode, text in [("ai", "春暖花开"), ("rumor", sample),
                       ("both", (sample * 80)[:catalog["limit"]]), ("both", sample)]:
        result = post(text=text, mode=mode)
        assert set(result["summary"]) == ({"ai", "rumor"} if mode == "both" else {mode})
        assert "".join(p["text"] for p in result["tokens"]) == text
        assert all(text[p["start"]:p["end"]] == p["text"] for p in result["pieces"])
        if len(text) > 252:
            assert len(result["blocks"]) > 1
        for task, item in result["summary"].items():
            assert 0 <= item["score"] <= 1 and item["positive"] == (item["score"] > item["cutoff"])
            for p in result["pieces"]:
                after = result["blocks"][p["block"]]["scores"][task] - p["delta"][task]
                assert -1e-8 <= after <= 1.00000001
        print(mode, len(text), len(result["blocks"]), result["device"], flush=True)
    for model in catalog["models"]:
        if model["default"] or ("--all" in sys.argv and model["available"]):
            item = post("compare", text=sample, model=model["id"])
            assert item["id"] == model["id"] and 0 <= item["score"] <= 1
            if model["default"]:
                assert abs(item["score"] - result["summary"][model["task"]]["score"]) < 1e-5
            print(item["id"], item["ms"], "ms", flush=True)


if __name__ == "__main__":
    check()
