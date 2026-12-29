"""Fetch the multilingual base ASR checkpoint for local-only inference."""
import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

repo = "Systran/faster-whisper-base"
dest = Path(__file__).resolve().parents[1] / "models/faster-whisper-base"


def main():
    dest.mkdir(parents=True, exist_ok=True)
    meta = requests.get(f"https://huggingface.co/api/models/{repo}?blobs=true", timeout=30)
    meta.raise_for_status()
    rev = meta.json()["sha"]
    print(repo, rev, flush=True)
    for info in meta.json()["siblings"]:
        name = info["rfilename"]
        if name not in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
            continue
        target = dest / name
        temp = target.with_suffix(".part")
        url = f"https://huggingface.co/{repo}/resolve/{rev}/{name}"
        size = info["size"]
        step = 2 * 1024**2
        def download(start):
            end = min(size, start + step) - 1
            part = dest / f"{name}.{start}.part"
            if part.exists() and part.stat().st_size == end-start+1:
                return part
            for attempt in range(6):
                try:
                    headers = {"Range": f"bytes={start}-{end}"} if size > step else {}
                    with requests.get(url, headers=headers, timeout=(15, 45)) as r:
                        if len(r.content) != end-start+1 or (headers and not r.headers.get("Content-Range","").startswith(f"bytes {start}-")):
                            raise ValueError(f"HTTP {r.status_code}, invalid range {r.headers.get('Content-Range')}")
                        part.write_bytes(r.content)
                        return part
                except (requests.RequestException, ValueError) as exc:
                    print(start, attempt, type(exc).__name__, str(exc)[:55] if isinstance(exc, ValueError) else "", flush=True)
                    if attempt == 5:
                        raise
                    time.sleep(2)
        with ThreadPoolExecutor(5) as pool, temp.open("wb") as f:
            parts = list(pool.map(download, range(0, size, step)))
            for part in parts:
                f.write(part.read_bytes())
        if temp.stat().st_size != info["size"]:
            raise RuntimeError(f"{name} size mismatch")
        if "lfs" in info:
            with temp.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != info["lfs"]["sha256"]:
                    raise RuntimeError(f"{name} checksum mismatch")
        temp.replace(target)
        for part in parts:
            part.unlink()
        print(name, info["size"], flush=True)
    (dest / "revision.txt").write_text(rev, encoding="ascii")


if __name__ == "__main__":
    main()
