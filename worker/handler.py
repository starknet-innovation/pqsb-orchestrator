"""Public first-slot search for a bounded locktime interval."""
import ctypes
import os


def run(job):
    payload = job["input"]
    if not isinstance(payload, dict) or set(payload) != {"w_prefix", "v_prefix", "start", "count"}:
        raise ValueError("invalid public search request")
    start, count = payload["start"], payload["count"]
    if type(start) != int or type(count) != int or not 1 <= count <= 2**20 or not 0 <= start <= 2**32-count:
        raise ValueError("invalid locktime range")
    prefixes = []
    for field in ("w_prefix", "v_prefix"):
        value = payload[field]
        if not isinstance(value, str) or not 2 <= len(value) <= 22000:
            raise ValueError("invalid sighash prefix")
        prefix = bytes.fromhex(value)
        if prefix.hex() != value:
            raise ValueError("expected canonical lowercase hex")
        prefixes.append(prefix)
    a, b = prefixes
    search = ctypes.CDLL(os.path.join(os.path.dirname(__file__), "search.so")).search
    output = (ctypes.c_ubyte * count)()
    search.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_ubyte)]
    if search(a, len(a), b, len(b), start, count, output):
        raise RuntimeError("native search failed")
    return {"start": start, "count": count, "locktimes": [start+i for i, hit in enumerate(output) if hit]}


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": run})
