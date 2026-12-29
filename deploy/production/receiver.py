"""Loopback-only release endpoint. Only GitHub-issued, single-use OIDC identities are accepted."""
import concurrent.futures
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import re
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time

import jwt
import requests

ISSUER = "https://token.actions.githubusercontent.com"
REPO = "windymastter/zhiwei"
REPO_ID = "1516089370"
WORKFLOW = REPO + "/.github/workflows/release.yml@refs/heads/main"
REGISTRY = "https://ghcr.io/v2/" + REPO
ROOT = Path("/opt/zhiwei")
CACHE = ROOT / "layers"
KEYS = jwt.PyJWKClient(ISSUER + "/.well-known/jwks")
SHA = re.compile("sha256:[0-9a-f]{64}")


def require(ok):
    if not ok:
        raise ValueError("invalid release")


def identity(data):
    digest = data["digest"]
    require(SHA.fullmatch(digest))
    token = data["identity"]
    key = KEYS.get_signing_key_from_jwt(token)
    claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=ISSUER,
        audience="zhiwei-release-" + digest, options={"require":["exp","iat","jti","nbf"]})
    require(claims["repository"] == REPO and str(claims["repository_id"]) == REPO_ID)
    require(claims["workflow_ref"] == WORKFLOW and claims["ref"] == "refs/heads/main")
    require(claims["event_name"] in {"push","workflow_dispatch"})
    require(claims["runner_environment"] == "github-hosted")
    require(claims["workflow_sha"] == claims["sha"] and re.fullmatch("[0-9a-f]{40}",claims["sha"]))
    require(claims.get("job_workflow_ref",WORKFLOW) == WORKFLOW)
    # Reject replay across process restarts, including delayed duplicate webhook requests.
    tickets=ROOT/"tickets"
    tickets.mkdir(exist_ok=True)
    for p in tickets.glob("*.used"):
        if p.stat().st_mtime < time.time()-86400:
            p.unlink()
    (tickets/(hashlib.sha256(claims["jti"].encode()).hexdigest()+".used")).touch(exist_ok=False)
    return claims["sha"]


def checksum(path):
    with path.open("rb") as f:
        return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()


def acquire(digest, registry, revision):
    # No GitHub account token reaches the host. Validate compressed layers before import.
    CACHE.mkdir(exist_ok=True)
    headers={"Authorization":"Bearer "+registry,"Accept":"application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"}
    manifest=requests.get(REGISTRY+"/manifests/"+digest,headers=headers,timeout=40)
    manifest.raise_for_status()
    raw=manifest.content
    require("sha256:"+hashlib.sha256(raw).hexdigest()==digest)
    info=manifest.json()
    descriptors=[info["config"], *info["layers"]]
    require(len(descriptors)<=60 and sum(d["size"] for d in descriptors)<4*1024**3)

    def download(desc):
        d=desc["digest"]
        require(SHA.fullmatch(d))
        dst=CACHE/d[7:]
        if dst.is_file() and checksum(dst)==d:
            return dst
        tmp=dst.with_suffix(".part")
        for attempt in range(5):
            try:
                offset=tmp.stat().st_size if tmp.exists() else 0
                if offset>=desc["size"]:
                    offset=0
                head=dict(headers)
                if offset:
                    head["Range"]=f"bytes={offset}-"
                with requests.get(REGISTRY+"/blobs/"+d,headers=head,stream=True,timeout=(20,60)) as resp:
                    resp.raise_for_status()
                    with tmp.open("ab" if offset and resp.status_code==206 else "wb") as f:
                        for block in resp.iter_content(1024**2):
                            f.write(block)
                            require(f.tell()<=desc["size"])
                require(checksum(tmp)==d)
                tmp.replace(dst)
                print("Verified layer",d[7:19],desc["size"],flush=True)
                return dst
            except (requests.RequestException, ValueError):
                if attempt==4: raise
                time.sleep(2+attempt)
    paths=[download(info["config"])]
    config=json.loads(paths[0].read_bytes())
    require(config["config"]["Labels"]["org.opencontainers.image.revision"]==revision)
    require(config["os"]=="linux" and config["architecture"]=="amd64")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        paths.extend(pool.map(download,info["layers"]))
    def blob(tf,name,b):
        meta=tarfile.TarInfo(name)
        meta.size=len(b)
        tf.addfile(meta,io.BytesIO(b))
    index={"schemaVersion":2,"manifests":[{"mediaType":info["mediaType"],"size":len(raw),"digest":digest,
        "platform":{"architecture":"amd64","os":"linux"},
        "annotations":{"org.opencontainers.image.ref.name":"zhiwei:sha-"+revision,
                       "io.containerd.image.name":"docker.io/library/zhiwei:sha-"+revision}}]}
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        archive=Path(temp)/"image.tar"
        with tarfile.open(archive,"w") as tf:
            blob(tf,"oci-layout",b'{"imageLayoutVersion":"1.0.0"}')
            blob(tf,"index.json",json.dumps(index).encode())
            blob(tf,"blobs/sha256/"+digest[7:],raw)
            for path in set(paths):
                tf.add(path,"blobs/sha256/"+path.name)
        subprocess.run(["docker","image","load","--input",str(archive)],check=True,timeout=360)
    tag="zhiwei:sha-"+revision
    image_id=subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",tag],text=True).strip()
    require(SHA.fullmatch(image_id))
    require(image_id in {digest,info["config"]["digest"]})
    return image_id


class Release(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        if self.path!="/_release":
            self.send_error(404)
            return
        try:
            length=int(self.headers["Content-Length"])
            require(0<length<16384)
            data=json.loads(self.rfile.read(length))
            revision=identity(data)
        except Exception as exc:
            print("Identity rejected",type(exc).__name__,flush=True)
            self.send_error(403)
            return
        try:
            print("Deploying",revision,flush=True)
            image_id=acquire(data["digest"],data["registry"],revision)
            subprocess.run([str(ROOT/"release.sh"),revision,image_id],timeout=560,check=True)
        except Exception as exc:
            print("Release failed",type(exc).__name__,getattr(getattr(exc,"response",None),"status_code",None),flush=True)
            self.send_error(502)
            return
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"revision":revision}).encode())


if __name__=="__main__":
    HTTPServer(("127.0.0.1",18651),Release).serve_forever()
