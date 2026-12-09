// CPU fallback for the Ledger-assisted search. Input is two public BASE
// prefixes (W, V) in files. No signer material or scalar table is accepted.
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <openssl/sha.h>
#include <stdexcept>
#include <thread>
#include <vector>

using Bytes = std::vector<unsigned char>;
using Entries = std::array<unsigned char, 4>;
struct Hit {
  unsigned char slot;
  Entries entries;
  uint64_t top;
};
struct Mid {
  std::array<uint32_t, 8> state;
  Entries entries;
};
static SHA256_CTX fresh() {
  SHA256_CTX c;
  SHA256_Init(&c);
  return c;
}
static void add(SHA256_CTX &c, const unsigned char *p, size_t n) {
  SHA256_Update(&c, p, n);
}
static void le(SHA256_CTX &c, uint32_t x) {
  unsigned char b[4];
  for (int i = 0; i < 4; i++)
    b[i] = x >> (8 * i);
  add(c, b, 4);
}
static uint64_t first64(SHA256_CTX c) {
  unsigned char inner[32], out[32];
  SHA256_Final(inner, &c);
  c = fresh();
  add(c, inner, 32);
  SHA256_Final(out, &c);
  uint64_t v = 0;
  for (int i = 0; i < 8; i++)
    v = (v << 8) | out[i];
  return v;
}
static uint64_t folded(uint64_t a, uint64_t b) {
  uint64_t x = (a - b) * 2;
  return std::min(x, 0 - x);
}
static bool feasible(uint64_t v) {
  return v >= (1ull << 47) - (1ull << 39) - 4 &&
         v <= (1ull << 49) + (1ull << 39) + 4;
}
static Bytes file(const char *path) {
  std::ifstream f(path, std::ios::binary);
  return Bytes(std::istreambuf_iterator<char>(f), {});
}
struct Table {
  std::vector<Mid> mids;
  SHA256_CTX tail{};
  void build(const Bytes &v, int depth, int limit) {
    constexpr int end = 44 + 9852;
    Bytes header(v.begin(), v.begin() + 44);
    int size = 9852 - 10 * depth;
    header[42] = size & 255;
    header[43] = size >> 8;
    SHA256_CTX c = fresh();
    add(c, header.data(), 44);
    Entries entries{};
    // Iterate dummy pushes in wire order, descending vault entry number.
    auto visit = [&](auto &&self, SHA256_CTX ctx, int pos, int count,
                     int next) -> void {
      if (count == depth) {
        add(ctx, v.data() + pos, end - pos);
        Mid m;
        std::copy(ctx.h, ctx.h + 8, m.state.begin());
        m.entries = entries;
        std::reverse(m.entries.begin(), m.entries.begin() + depth);
        mids.push_back(m);
        tail = ctx;
        return;
      }
      for (int e = next; e >= depth - count; e--) {
        int at = 44 + 4582 - 85 + (164 - e) * 31;
        add(ctx, v.data() + pos, at - pos);
        pos = at;
        entries[count] = e;
        self(self, ctx, at + 10, count + 1, e - 1);
      }
    };
    visit(visit, c, 44, 0, limit);
  }
  std::vector<Hit> scan(int slot, uint64_t hub, const Bytes &tail_bytes) const {
    unsigned workers =
        std::min(8u, std::max(1u, std::thread::hardware_concurrency()));
    std::vector<std::vector<Hit>> buffers(workers);
    std::vector<std::thread> threads;
    for (unsigned t = 0; t < workers; t++)
      threads.emplace_back([&, t] {
        for (size_t i = t * mids.size() / workers;
             i < (t + 1) * mids.size() / workers; i++) {
          auto c = tail;
          std::copy(mids[i].state.begin(), mids[i].state.end(), c.h);
          add(c, tail_bytes.data(), tail_bytes.size());
          uint64_t d = folded(hub, first64(c));
          if (feasible(d))
            buffers[t].push_back({(unsigned char)slot, mids[i].entries, d});
        }
      });
    std::vector<Hit> result;
    for (auto &thread : threads)
      thread.join();
    for (auto &b : buffers)
      result.insert(result.end(), b.begin(), b.end());
    return result;
  }
};
static void write32(uint32_t x) {
  unsigned char b[4];
  for (int i = 0; i < 4; i++)
    b[3 - i] = x >> (8 * i);
  fwrite(b, 1, 4, stdout);
}
int main(int argc, char **argv) {
  if (argc != 3 && argc != 4)
    return 2;
  Bytes w = file(argv[1]), v = file(argv[2]);
  constexpr size_t end = 44 + 9852;
  if (v.size() <= end + 4 || w.size() != v.size() + 84 || v[41] != 253 ||
      v[42] != 124 || v[43] != 38)
    return 2;
  Table pairs, triples, quads;
  pairs.build(v, 2, 164);
  triples.build(v, 3, 164);
  quads.build(v, 4, 88);
  auto a = fresh(), b = fresh();
  add(a, w.data(), w.size());
  add(b, v.data(), v.size());
  Bytes suffix(v.begin() + end, v.end());
  suffix.resize(suffix.size() + 8, 0);
  suffix[suffix.size() - 4] = 1;
  uint32_t sequence = 0;
  for (int i = 0; i < 4; i++)
    sequence |= uint32_t(v[end + i]) << (8 * i);
  uint32_t begin = argc == 4 ? std::stoul(argv[3]) : 500000000;
  uint32_t end_lt = argc == 4 ? begin + 1 : 500000000 + (1u << 29);
  for (uint32_t lt = begin; lt < end_lt; lt++) {
    auto cw = a, cv = b;
    le(cw, lt);
    le(cw, 1);
    le(cv, lt);
    le(cv, 1);
    uint64_t zw = first64(cw), zv = first64(cv), base = folded(zw, zv);
    if (!feasible(base))
      continue;
    for (int i = 0; i < 4; i++)
      suffix[suffix.size() - 8 + i] = lt >> (8 * i);
    std::vector<Hit> hits{{0, {}, base}};
    bool viable = true;
    for (int slot : {1, 2, 4, 3}) {
      const auto &table = slot <= 2 ? pairs : slot == 4 ? triples : quads;
      auto list = table.scan(slot, (slot == 1 || slot == 3) ? zw : zv, suffix);
      if (list.empty()) {
        viable = false;
        break;
      }
      hits.insert(hits.end(), list.begin(), list.end());
    }
    if (!viable)
      continue;
    write32(sequence);
    write32(lt);
    write32(hits.size());
    for (const auto &hit : hits) {
      fwrite(&hit.slot, 1, 1, stdout);
      fwrite(hit.entries.data(), 1, 4, stdout);
      write32(hit.top >> 32);
      write32(hit.top);
    }
    fflush(stdout);
  }
}
