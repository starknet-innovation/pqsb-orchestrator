"""One bounded GPU check using the public synthetic upstream spend fixture.

Call with RUNPOD_API_KEY in the process environment and runpodctl on PATH.
"""
import json
from pathlib import Path
import subprocess
import sys
import urllib.parse
import urllib.request
import os

from reserve_gpu import reserve

repo = Path(__file__).resolve().parents[1]
endpoint = sys.argv[1]
def cli(*args):
    return json.loads(subprocess.check_output(["runpodctl", *args], text=True))

config = cli("serverless","get",endpoint)
if config.get("name") != "pqsb-orchestrator-legacy124" or config.get("workersMax") != 1 or config.get("workersMin") != 0:
    raise SystemExit("unexpected endpoint settings")
# Runpod API fields use milliseconds for execution and seconds for idle time.
if config.get("executionTimeoutMs") != 60000 or config.get("idleTimeout") != 5:
    raise SystemExit("unexpected endpoint timeouts")
sku = "NVIDIA GeForce RTX 4090"
req = urllib.request.Request("https://api.runpod.io/v2/catalog/gpus/"+urllib.parse.quote(sku,safe=""),
                             headers={"Authorization":"Bearer "+os.environ["RUNPOD_API_KEY"]})
with urllib.request.urlopen(req,timeout=15) as response:
    rate = json.load(response)["price"]["serverless"]
if not 0 < rate <= 2:
    raise ValueError("catalog price exceeds reservation assumptions")
fixture = json.loads((repo/"tests/spend.json").read_text())
start = fixture["locktime"]-512
payload = {k:fixture[k] for k in ("w_prefix","v_prefix")}
payload.update(start=start,count=1024)
# $2 covers an hour at the allowed rate. A single worker, one bounded job,
# and scale-to-zero provide margin for startup, execution and idle billing.
ticket = reserve(200)
print("Reservation",ticket,flush=True)
run = subprocess.run(["runpodctl","serverless","run",endpoint,"--input","-","--wait","10m"],
                     input=json.dumps(payload),text=True,capture_output=True)
if run.returncode:
    raise RuntimeError("GPU invocation failed: "+(run.stderr or run.stdout)[-500:])
result = json.loads(run.stdout)
hits = result["output"]["locktimes"]
sys.path.insert(0,str(repo))
from worker.public_filter import candidate
from hashlib import sha256
import struct
def digest(p,lock):
    return sha256(sha256(bytes.fromhex(p)+struct.pack("<II",lock,1)).digest()).digest()
expected = [x for x in range(start,start+1024) if candidate(digest(payload["w_prefix"],x),digest(payload["v_prefix"],x))]
if result["status"]!="COMPLETED" or hits!=expected or fixture["locktime"] not in hits:
    raise ValueError("GPU failed differential check")
print(json.dumps({k:result.get(k) for k in ("id","status","executionTime","delayTime")}), "verified",len(hits),"candidates")
