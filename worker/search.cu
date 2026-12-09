// Fixed-sequence, variable-locktime k5 first-slot search over two BASE
// sighashes. Compile with -DPQSB_CPU using a C++ compiler for CPU differential
// tests.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <vector>
#ifndef PQSB_CPU
#include <cuda_runtime.h>
#define BOTH __host__ __device__
#else
#define BOTH
#endif
using Word = uint32_t;
using Byte = uint8_t;
struct Hash {
  Word w[8];
};
struct Tail {
  Hash prefix;
  Byte blocks[128];
  int bytes, lock;
};

BOTH static Word rotate(Word x, unsigned n) {
  return (x >> n) | (x << (32 - n));
}
BOTH static Word read_be(const Byte *p) {
  return (Word(p[0]) << 24) | (Word(p[1]) << 16) | (Word(p[2]) << 8) | p[3];
}
BOTH static Hash initial() {
  return {{0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f,
           0x9b05688c, 0x1f83d9ab, 0x5be0cd19}};
}
BOTH static void compress(Hash &h, const Byte *block) {
  const Word k[64] = {
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
      0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
      0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
      0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
      0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
      0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
      0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
      0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
      0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
  Word w[64];
  for (int i = 0; i < 16; ++i)
    w[i] = read_be(block + 4 * i);
  for (int i = 16; i < 64; ++i) {
    Word x = w[i - 15], y = w[i - 2];
    w[i] = w[i - 16] + (rotate(x, 7) ^ rotate(x, 18) ^ (x >> 3)) + w[i - 7] +
           (rotate(y, 17) ^ rotate(y, 19) ^ (y >> 10));
  }
  Word a = h.w[0], b = h.w[1], c = h.w[2], d = h.w[3], e = h.w[4], f = h.w[5],
       g = h.w[6], z = h.w[7];
  for (int i = 0; i < 64; ++i) {
    Word t = z + (rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)) +
             ((e & f) ^ (~e & g)) + k[i] + w[i];
    Word u = (rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)) +
             ((a & b) ^ (a & c) ^ (b & c));
    z = g;
    g = f;
    f = e;
    e = d + t;
    d = c;
    c = b;
    b = a;
    a = t + u;
  }
  Word out[] = {a, b, c, d, e, f, g, z};
  for (int i = 0; i < 8; ++i)
    h.w[i] += out[i];
}
// Prefix ends immediately before locktime. Append locktime, SIGHASH_ALL and SHA
// padding.
static Tail prepare(const Byte *p, int n) {
  Tail t{};
  t.prefix = initial();
  int pos = 0;
  for (; pos + 64 <= n; pos += 64)
    compress(t.prefix, p + pos);
  t.lock = n - pos;
  std::memcpy(t.blocks, p + pos, t.lock);
  t.blocks[t.lock + 4] = 1;
  t.blocks[t.lock + 8] = 0x80;
  t.bytes = t.lock + 17 <= 64 ? 64 : 128;
  uint64_t bits = uint64_t(n + 8) * 8;
  for (int i = 0; i < 8; i++)
    t.blocks[t.bytes - 1 - i] = Byte(bits >> (8 * i));
  return t;
}
BOTH static Hash outer_hash(Hash inner) {
  Byte outer[64] = {};
  outer[32] = 0x80;
  outer[62] = 1;
  for (int i = 0; i < 32; i++)
    outer[i] = Byte(inner.w[i / 4] >> (24 - 8 * (i % 4)));
  Hash h = initial();
  compress(h, outer);
  return h;
}
BOTH static Hash digest(Tail t, Word lock) {
  for (int i = 0; i < 4; i++)
    t.blocks[t.lock + i] = Byte(lock >> (8 * i));
  for (int i = 0; i < t.bytes; i += 64)
    compress(t.prefix, t.blocks + i);
  return outer_hash(t.prefix);
}
BOTH static int compare(Hash a, Hash b) {
  for (int i = 0; i < 8; i++)
    if (a.w[i] != b.w[i])
      return a.w[i] < b.w[i] ? -1 : 1;
  return 0;
}
BOTH static Hash sub(Hash a, Hash b) {
  uint64_t borrow = 0;
  for (int i = 7; i >= 0; i--) {
    uint64_t x = a.w[i], y = uint64_t(b.w[i]) + borrow;
    a.w[i] = Word(x - y);
    borrow = x < y;
  }
  return a;
}
BOTH static bool hit(Hash a, Hash b) {
  const Hash q = {{0xffffffff, 0xffffffff, 0xffffffff, 0xfffffffe, 0xbaaedce6,
                   0xaf48a03b, 0xbfd25e8c, 0xd0364141}};
  const Hash zero = {};
  if (compare(a, q) >= 0)
    a = sub(a, q);
  if (compare(b, q) >= 0)
    b = sub(b, q);
  Hash d = compare(a, b) >= 0 ? sub(a, b) : sub(q, sub(b, a));
  Hash neg = sub(q, d);
  d = compare(d, neg) >= 0 ? sub(d, neg) : sub(d, sub(zero, d));
  neg = sub(q, d);
  if (compare(neg, d) < 0)
    d = neg;
  const Hash low = {{0x00007f80, 0x00000000, 0x00000000, 0x00000000, 0x00000000,
                     0x00000000, 0x00000000, 0x00000001}};
  const Hash high = {{0x0002007f, 0xffffffff, 0xffffffff, 0xffffffff,
                      0xffffffff, 0xffffffff, 0xffffffff, 0xfffffffe}};
  return compare(d, low) >= 0 && compare(d, high) <= 0;
}
#ifndef PQSB_CPU
static __global__ void sweep(Tail a, Tail b, Word start, int count, Byte *out) {
  int i = blockDim.x * blockIdx.x + threadIdx.x;
  if (i < count)
    out[i] = hit(digest(a, start + i), digest(b, start + i));
}
#endif
extern "C" int search(const Byte *a, int na, const Byte *b, int nb, Word start,
                      int count, Byte *out) {
  if (!a || !b || !out || na < 1 || nb < 1 || na > 11000 || nb > 11000 ||
      count < 1 || count > 1048576 ||
      uint64_t(start) + count > (uint64_t(1) << 32))
    return -1;
  Tail left = prepare(a, na), right = prepare(b, nb);
#ifdef PQSB_CPU
  for (int i = 0; i < count; i++)
    out[i] = hit(digest(left, start + i), digest(right, start + i));
  return 0;
#else
  Byte *device = nullptr;
  auto err = cudaMalloc(&device, count);
  if (err != cudaSuccess)
    return int(err);
  sweep<<<(count + 127) / 128, 128>>>(left, right, start, count, device);
  err = cudaGetLastError();
  if (err == cudaSuccess)
    err = cudaMemcpy(out, device, count, cudaMemcpyDeviceToHost);
  auto cleanup = cudaFree(device);
  return int(err == cudaSuccess ? cleanup : err);
#endif
}

// Enumerate k-element subsets by their combinatorial number system rank:
// rank = sum(choose(entry[i]-1,i+1)) for increasing one-based entry ids.
BOTH static Word choose(int n, int k) {
  if (n < k)
    return 0;
  uint64_t value = 1;
  for (int i = 1; i <= k; i++)
    value = value * (n - i + 1) / i;
  return Word(value);
}
struct SubsetWork {
  Hash prefix, hub;
  int start_byte, first_entry, padded_size, k;
};
BOTH static bool subset_hit(const SubsetWork &work, const Byte *p, Word rank) {
  int cuts[4], upper = 163;
  for (int j = work.k; j > 0; j--) {
    int lo = j - 1, hi = upper;
    while (lo < hi) {
      int mid = (lo + hi + 1) / 2;
      if (choose(mid, j) <= rank)
        lo = mid;
      else
        hi = mid - 1;
    }
    cuts[work.k - j] = work.first_entry + (163 - lo) * 31;
    rank -= choose(lo, j);
    upper = lo - 1;
  }
  Hash inner = work.prefix;
  int read = work.start_byte, cut = 0;
  for (int pos = work.start_byte; pos < work.padded_size; pos += 64) {
    Byte block[64];
    for (int i = 0; i < 64; i++) {
      if (cut < work.k && read == cuts[cut]) {
        read += 10;
        cut++;
      }
      block[i] = p[read++];
    }
    compress(inner, block);
  }
  return hit(work.hub, outer_hash(inner));
}
#ifndef PQSB_CPU
static __global__ void sweep_subsets(SubsetWork work, const Byte *p, Word start,
                                     int count, Byte *out) {
  int i = blockDim.x * blockIdx.x + threadIdx.x;
  if (i < count)
    out[i] = subset_hit(work, p, start + i);
}
#endif
// p is the full uncut V sighash preimage with a corrected CompactSize and its
// final padding already calculated for k removals. Each dummy push is 10 bytes.
extern "C" int subsets(const Byte *p, int n, int first, const Byte *hub, int k,
                       Word start, int count, Byte *out) {
  if (!p || !hub || !out || k < 2 || k > 4 || n > 11200 || first < 0 ||
      first + 163 * 31 + 10 > n - 64 || (n - 10 * k) % 64 || count < 1 ||
      count > 1048576 || uint64_t(start) + count > choose(164, k))
    return -1;
  SubsetWork w{};
  w.k = k;
  w.first_entry = first;
  w.padded_size = n - 10 * k;
  w.prefix = initial();
  w.start_byte = first / 64 * 64;
  for (int pos = 0; pos < w.start_byte; pos += 64)
    compress(w.prefix, p + pos);
  for (int i = 0; i < 8; i++)
    w.hub.w[i] = read_be(hub + 4 * i);
#ifdef PQSB_CPU
  for (int i = 0; i < count; i++)
    out[i] = subset_hit(w, p, start + i);
  return 0;
#else
  Byte *device = nullptr, *result = nullptr;
  cudaError_t err = cudaMalloc(&device, n);
  if (err != cudaSuccess)
    return int(err);
  err = cudaMalloc(&result, count);
  if (err == cudaSuccess)
    err = cudaMemcpy(device, p, n, cudaMemcpyHostToDevice);
  if (err == cudaSuccess) {
    sweep_subsets<<<(count + 127) / 128, 128>>>(w, device, start, count,
                                                result);
    err = cudaGetLastError();
  }
  if (err == cudaSuccess)
    err = cudaMemcpy(out, result, count, cudaMemcpyDeviceToHost);
  cudaFree(result);
  cudaFree(device);
  return int(err);
#endif
}
