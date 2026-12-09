"""Generate the synthetic spend used to check public search and signer conformance."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch

upstream = Path(sys.argv[1]).resolve()
revision = subprocess.check_output(["git", "-C", upstream, "rev-parse", "HEAD"], text=True).strip()
if revision != "d1208dc97ca2e26502927505f06f608160c34643":
    raise ValueError("unexpected upstream revision")
sys.path.insert(0, str(upstream / "bare_legacy"))
from legacy_compiler import LegacyTx, find_and_delete, generate_legacy_vault, pack_legacy_spec, strip_separators, varint, verify_solved_legacy_tx

name = "k5-124b-cs"
vault = generate_legacy_vault(name, insecure_test_seed="pqsb-orchestrator public fixture")
tx = LegacyTx("ab"*32, 0, 0x80000000, 0x20000000, [(45000, b"\x00\x14"+bytes(range(20)))])
with patch("secrets.token_bytes", return_value=hashlib.sha256(b"public fixture nonce").digest()):
    spec = pack_legacy_spec(vault, tx, seq_start=tx.sequence)
with tempfile.TemporaryDirectory() as work:
    batch = Path(work)/"batch"
    batch.write_bytes(struct.pack("<I", 1)+spec)
    output = Path(work)/"solution"
    subprocess.run([upstream/"bare_legacy/legacy_cpu_solver", "--batch", batch, "--out", output, "--threads", "4"], check=True, stdout=sys.stderr)
    record = json.loads(output.read_text())["spends"][0]
result = verify_solved_legacy_tx(vault, tx, record)
tx.sequence = record["seq"]
tx.locktime = record.get("lt", record.get("locktime"))
tx.script_sig = vault.script_sig(tx, record["picks"], record["subs"])
if len(sys.argv) > 2:
    def verdict(raw):
        line = f"{vault.script.hex()} 50000 {raw.hex()} 0\n"
        return subprocess.check_output([sys.argv[2]], input=line, text=True).strip()
    raw = bytearray(tx.serialize())
    assert verdict(raw) == "1"
    raw[-1] ^= 1
    assert verdict(raw) == "0"
    print("Bitcoin consensus library accepted spend and rejected locktime mutation",file=sys.stderr)
w, v = strip_separators(vault.script), strip_separators(vault.script[vault.v0:])
def prefix(script):
    return tx.head_bytes()+varint(len(script))+script+struct.pack("<I", tx.sequence)+tx.outs_bytes()
pairs = [(v,w)]
for hub, subset in zip((w,v,w,v), record["subs"]):
    sub = v
    for entry in subset:
        sub = find_and_delete(sub, vault.J[entry-1])
    pairs.append((hub,sub))
print(json.dumps({"profile":name, "sequence":tx.sequence, "locktime":tx.locktime,
                  "w_prefix":prefix(w).hex(), "v_prefix":prefix(v).hex(), "txid":result["txid"], "subsets":record["subs"],
                  "slot_digests":[[tx.legacy_digest(a).to_bytes(32,"big").hex(),tx.legacy_digest(b).to_bytes(32,"big").hex()] for a,b in pairs]}))
