"""Integration checks with user-selected local test fixtures, without sending data off-machine."""
import argparse
import io
import json
from pathlib import Path
import time
import zipfile

from check_workbench import client,url

jobs=url+"/api/v1/jobs"


def check_file(kind,path,voice):
    headers={"X-Media-Kind":kind,"X-Speech":"1" if voice else "0"}
    r=client.post(jobs,data=path.read_bytes(),headers=headers,timeout=30)
    r.raise_for_status()
    task=r.json()
    endpoint=jobs+"/"+task["id"]
    auth={"X-Job-Token":task["token"]}
    assert client.get(endpoint,timeout=10).status_code==404
    assert client.delete(endpoint,timeout=10).status_code==404
    try:
        for _ in range(500):
            item=client.get(endpoint,headers=auth,timeout=30).json()
            if item["status"]=="done":
                result=item["result"]
                rows=result["rows"]
                print(kind,len(rows),result.get("notes",[]),flush=True)
                if kind=="image":
                    assert rows and all(0<=r["confidence"]<=1 and len(r["box"])==4 for r in rows)
                else:
                    sources=set(x for r in rows for x in r["source"].split(" · "))
                    print("Detected channels",sources)
                    if rows:
                        assert all(0<=r["start"]<=r["end"]<=result["duration"]+.01 for r in rows)
                        if any("请记得带上学生证" in r["text"] and r["source"]=="字幕" for r in rows):
                            assert any("图书馆" in r.get("context","") and "risk" in r for r in rows)
                    if voice:
                        assert "语音" in sources
                break
            assert item["status"]!="error",item
            time.sleep(1)
        else:
            raise TimeoutError
    finally:
        client.delete(endpoint,headers=auth,timeout=10)
    assert client.get(endpoint,headers=auth,timeout=10).status_code==404


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--image",type=Path)
    parser.add_argument("--video",type=Path)
    parser.add_argument("--voice",action="store_true",help="require successful speech transcription")
    args=parser.parse_args()
    with zipfile.ZipFile(io.BytesIO(client.get(url+"/api/v1/extension.zip",timeout=15).content)) as z:
        assert json.loads(z.read("manifest.json"))["manifest_version"]==3
        assert z.testzip() is None
    assert client.post(jobs,data=b"not image",headers={"X-Media-Kind":"image"},timeout=10).status_code==415
    if args.image:
        check_file("image",args.image,False)
    if args.video:
        check_file("video",args.video,args.voice)
    print("OK")
