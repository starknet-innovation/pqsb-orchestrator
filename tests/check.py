import ctypes
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from worker.public_filter import candidate


def digest(prefix, locktime):
    return hashlib.sha256(hashlib.sha256(prefix + struct.pack("<II", locktime, 1)).digest()).digest()


for v in json.loads((root / "tests/predicate.json").read_text()):
    if v["sign"]:
        assert candidate(bytes.fromhex(v["first"]), bytes.fromhex(v["second"]))

with tempfile.TemporaryDirectory() as work:
    lib = Path(work) / "search.so"
    subprocess.run(["c++", "-O3", "-shared", "-fPIC", "-std=c++17", "-x", "c++", "-DPQSB_CPU",
                    str(root / "worker/search.cu"), "-o", str(lib)], check=True)
    search = ctypes.CDLL(str(lib)).search
    search.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_ubyte)]
    hits = 0
    for length in (32, 46, 47, 48, 55, 56, 63, 64, 65, 9937):
        a, b = b"x"*length, b"y"*(length+1)
        n = 8192
        out = (ctypes.c_ubyte * n)()
        start = 2**32-n
        assert search(a, len(a), b, len(b), start, n, out) == 0
        # Copying the prefix state mirrors the native midstate optimization.
        for i in range(n):
            expected = candidate(digest(a, start+i), digest(b, start+i))
            assert expected == bool(out[i]), (length, i)
            hits += expected
    assert hits > 0
    print(f"81920 searches match hashlib, including {hits} public candidates")
    spend = json.loads((root / "tests/spend.json").read_text())
    for z0, z1 in spend["slot_digests"]:
        assert candidate(bytes.fromhex(z0), bytes.fromhex(z1))
    w, v = (bytes.fromhex(spend[name]) for name in ("w_prefix", "v_prefix"))
    lock = spend["locktime"]
    assert [digest(v, lock).hex(), digest(w, lock).hex()] == spend["slot_digests"][0]
    out = (ctypes.c_ubyte * 1)()
    assert search(w, len(w), v, len(v), lock, 1, out) == 0 and out[0] == 1
    from math import comb
    from worker.subsets import subset_range
    for slot, ids in enumerate(spend["subsets"],1):
        rank = sum(comb(e-1, j) for j,e in enumerate(sorted(ids),1))
        assert rank in subset_range(ctypes.CDLL(str(lib)), w, v, lock, slot, rank-3, 7)
