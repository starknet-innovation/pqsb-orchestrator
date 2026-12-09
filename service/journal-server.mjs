import { createServer } from "node:http";
import { authorize, recover, JournalError } from "./journal.mjs";

const bucket = "pqsb-orchestrator-spend-journal";
const kmsVersion = "projects/pqsb-orchestrator/locations/europe-west2/keyRings/spend-journal/cryptoKeys/receipt-v1/cryptoKeyVersions/1";
async function token() {
  const res = await fetch("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token", {
    headers:{"Metadata-Flavor":"Google"}, signal:AbortSignal.timeout(3000), redirect:"error"
  });
  if (!res.ok) throw new Error("Identity unavailable");
  return (await res.json()).access_token;
}
async function cloud(url, options = {}) {
  const headers = {...options.headers, Authorization:"Bearer " + await token()};
  return fetch(url, {...options, headers, signal:AbortSignal.timeout(8000),redirect:"error"});
}
const storage = {
  async createIfAbsent(key, body) {
    const url = "https://storage.googleapis.com/upload/storage/v1/b/" + bucket +
      "/o?uploadType=media&ifGenerationMatch=0&name=" + key;
    const r = await cloud(url,{method:"POST",headers:{"Content-Type":"application/octet-stream"},body});
    if (!r.ok && r.status !== 412) throw new Error("Journal write failed");
  },
  async read(key) {
    const r = await cloud("https://storage.googleapis.com/storage/v1/b/"+bucket+"/o/"+key+"?alt=media");
    if (r.status === 404) return null;
    if (!r.ok) throw new Error("Journal read failed");
    return Buffer.from(await r.arrayBuffer());
  },
};
async function signWith(version,payload) {
  const r = await cloud("https://cloudkms.googleapis.com/v1/"+version+":asymmetricSign",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(payload)
  });
  if (!r.ok) throw new Error("Receipt signer unavailable");
  const result = await r.json();
  if (result.name !== version || !result.signature) throw new Error("Invalid KMS response");
  return Buffer.from(result.signature,"base64");
}
async function issue(digest) {
  const b64 = digest.toString("base64");
  const [classical,hashBased] = await Promise.all([
    signWith(kmsVersion,{digest:{sha256:b64}}),
    signWith(kmsVersion.replace("/receipt-v1/","/receipt-slh-v1/"),{data:b64})
  ]);
  if (hashBased.length !== 7856) throw new Error("Invalid SLH-DSA receipt");
  return {classical,hashBased};
}
// Cache completed dual receipts so an approved recovery read is repeatable
// without asking either KMS key to sign again.
async function sign(digest) {
  const name = "dual-v1-" + digest.toString("hex");
  let bytes = await storage.read(name);
  if (!bytes) {
    const {classical, hashBased} = await issue(digest);
    await storage.createIfAbsent(name,Buffer.concat([hashBased,classical]));
    bytes = await storage.read(name);
  }
  if (!bytes || bytes.length < 7856+8 || bytes.length > 7856+72)
    throw new Error("Unreadable receipt");
  return {hashBased:bytes.subarray(0,7856),classical:bytes.subarray(7856)};
}
createServer(async (req,res) => {
  res.setHeader("Cache-Control","no-store");
  if (!["/v1/authorize","/v1/recover"].includes(req.url)) { res.writeHead(404).end(); return; }
  if (req.method !== "POST") { res.writeHead(405,{Allow:"POST"}).end(); return; }
  try {
    let chunks=[], n=0;
    for await (const chunk of req) {
      n+=chunk.length;
      if (n>1024) throw new JournalError(413,"Request too large");
      chunks.push(chunk);
    }
    let input;
    try { input=JSON.parse(Buffer.concat(chunks).toString()); }
    catch { throw new JournalError(400,"Invalid JSON"); }
    const result = await (req.url === "/v1/recover" ? recover : authorize)(input,storage,sign);
    res.writeHead(200,{"Content-Type":"application/json"}).end(JSON.stringify(result));
  } catch(error) {
    const status = error instanceof JournalError ? error.status : 503;
    res.writeHead(status).end(status===503 ? "Journal unavailable" : error.message);
  }
}).listen(Number(process.env.PORT || 8080),"0.0.0.0");
