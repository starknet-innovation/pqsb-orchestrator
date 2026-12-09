"""Cross-check every search stage against the independently solved upstream fixture."""

import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
fixture = json.loads((root / "tests/spend.json").read_text())
order = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
with tempfile.TemporaryDirectory() as work:
    w, v = [Path(work) / name for name in ("w", "v")]
    w.write_bytes(bytes.fromhex(fixture["w_prefix"]))
    v.write_bytes(bytes.fromhex(fixture["v_prefix"]))
    frame = subprocess.check_output([sys.argv[1], w, v, str(fixture["locktime"])])
seq, lt, count = struct.unpack_from(">III", frame)
assert (seq, lt) == (fixture["sequence"], fixture["locktime"])
assert len(frame) == 12 + 13 * count
hints = {
    frame[i : i + 5]: int.from_bytes(frame[i + 5 : i + 13], "big")
    for i in range(12, len(frame), 13)
}
for slot, (left, right) in enumerate(fixture["slot_digests"]):
    entries = bytes(sorted(fixture["subsets"][slot - 1])) if slot else b""
    key = bytes([slot]) + entries.ljust(4, b"\x00")
    delta = 2 * (int(left, 16) - int(right, 16)) % order
    assert abs(hints[key] - (min(delta, order - delta) >> 192)) <= 4
print("All five public search stages retained the independently solved spend.")
