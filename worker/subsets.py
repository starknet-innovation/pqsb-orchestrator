"""Public inputs for the four k5 FindAndDelete predicates."""
import ctypes
from hashlib import sha256
from math import comb
import struct

# k5-124b-cs script suffix, immediately after the separator at offset 84.
V_SIZE = 9937 - 85
FIRST = 44 + 4582 - 85
DUMMY_X = (1,2,3,4,6,8,12,13,14,16,20,22,25,27,32,33,38,39,43,44,45,47,48,52,56,57,
           59,61,63,64,66,69,73,74,76,77,81,82,83,85,88,89,90,91,95,97,102,104,106,107,
           110,111,112,115,118,119,123,126)


def subset_input(v, locktime, slot):
    k = (2, 2, 4, 3)[slot-1]
    if v[41:44] != b"\xfd"+struct.pack("<H",V_SIZE) or len(v) < 44+V_SIZE+5:
        raise ValueError("unexpected k5 V prefix")
    for idx in range(164):
        offset = FIRST+(163-idx)*31
        push = bytes((9,0x30,6,2,1,DUMMY_X[idx%58],2,1,idx//58+1,1))
        if v[offset:offset+10]!=push:
            raise ValueError("unexpected FindAndDelete entry")
    full = v[:42]+struct.pack("<H",V_SIZE-k*10)+v[44:]+struct.pack("<II",locktime,1)
    reduced = len(full)-k*10
    return full+b"\x80"+bytes((-reduced-9)%64)+struct.pack(">Q",reduced*8), k


def subset_range(lib, w, v, locktime, slot, start, count):
    if type(locktime)!=int or not 0<=locktime<2**32 or type(slot)!=int or not 1<=slot<=4:
        raise ValueError("invalid subset job")
    padded,k = subset_input(v,locktime,slot)
    if not 0<=start<=comb(164,k)-count:
        raise ValueError("subset rank outside profile")
    hub = w if slot in (1,3) else v
    digest = sha256(sha256(hub+struct.pack("<II",locktime,1)).digest()).digest()
    output=(ctypes.c_ubyte*count)()
    fn=lib.subsets
    fn.argtypes=[ctypes.c_char_p,ctypes.c_int,ctypes.c_int,ctypes.c_char_p,ctypes.c_int,
                 ctypes.c_uint32,ctypes.c_int,ctypes.POINTER(ctypes.c_ubyte)]
    if fn(padded,len(padded),FIRST,digest,k,start,count,output):
        raise RuntimeError("native subset search failed")
    return [start+i for i,v in enumerate(output) if v]
