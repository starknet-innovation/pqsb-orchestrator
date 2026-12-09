import { createHash, createPublicKey, ECDH, verify } from "node:crypto";

// Every field has a fixed length. The two domains keep a vault endorsement
// and the journal receipt distinct from each other and Bitcoin sighashes.
export const requestDomain = Buffer.from("pqsb/k5-124b-cs/mainnet/journal/request/v1\0");
export const receiptDomain = Buffer.from("pqsb/k5-124b-cs/mainnet/journal/receipt/v1\0");
export const hash = data => createHash("sha256").update(data).digest();
export class JournalError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}
const invalid = () => { throw new JournalError(400, "Invalid journal request"); };
function bytes(value, length) {
  if (typeof value !== "string" || value.length !== length * 2 || !/^[0-9a-f]+$/.test(value)) invalid();
  return Buffer.from(value, "hex");
}
export function selection(value) {
  // compressed vault co-signing key | SHA256(script) | approved template
  // digest | sequence | locktime | five scalar indices | eleven chain indices
  const body = bytes(value, 121);
  const pub = body.subarray(0, 33);
  if (pub[0] !== 2 && pub[0] !== 3) invalid();
  const sequence = body.readUInt32BE(97), locktime = body.readUInt32BE(101);
  if (sequence < 0x80000000 || locktime < 500000000 || locktime >= 500000000 + 2**29) invalid();
  const scalars = body.subarray(105, 110), chains = body.subarray(110);
  if (new Set(scalars).size !== 5 || scalars.some(s => s >= 210) ||
      new Set(chains).size !== 11 || chains.some(e => e < 1 || e > 164)) invalid();
  for (const [a,b] of [[0,2],[2,4],[4,8],[8,11]])
    for (let i=a+1;i<b;i++) if (chains[i] <= chains[i-1]) invalid();
  return body;
}
function vaultKey(pub) {
  const full = ECDH.convertKey(pub, "secp256k1", undefined, undefined, "uncompressed");
  return createPublicKey({ format: "jwk", key: { kty:"EC", crv:"secp256k1",
    x: full.subarray(1,33).toString("base64url"), y: full.subarray(33).toString("base64url") } });
}

export async function authorize(input, storage, sign) {
  if (!input || Object.keys(input).sort().join(",") !== "endorsement,selection") invalid();
  const body = selection(input.selection), pub = body.subarray(0,33);
  if (typeof input.endorsement !== "string" || !/^(?:[0-9a-f]{2}){8,72}$/.test(input.endorsement)) invalid();
  let endorsed = false;
  try {
    endorsed = verify("sha256", Buffer.concat([requestDomain,body]), vaultKey(pub), Buffer.from(input.endorsement,"hex"));
  } catch { invalid(); }
  if (!endorsed) throw new JournalError(403,"Invalid vault endorsement");

  // A single record per hardened vault key covers every outpoint and every
  // script version it could derive. Never key the reservation by transaction.
  const key = hash(pub).toString("hex");
  await storage.createIfAbsent(key,body);
  const stored = await storage.read(key);
  if (!stored.equals(body)) throw new JournalError(409,"Vault already bound to another selection");
  const digest = hash(Buffer.concat([receiptDomain,stored]));
  const signature = await sign(digest);
  return {selection: stored.toString("hex"), signature: signature.toString("hex")};
}
