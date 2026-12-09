import assert from "node:assert/strict";
import { generateKeyPairSync, sign, verify } from "node:crypto";
import { authorize, recover, recoveryDomain, requestDomain, receiptDomain } from "../service/journal.mjs";

const owner = generateKeyPairSync("ec",{namedCurve:"secp256k1"});
const journal = generateKeyPairSync("ec",{namedCurve:"prime256v1"});
const key = owner.publicKey.export({format:"jwk"});
const compressed = Buffer.concat([Buffer.of(2 + (Buffer.from(key.y,"base64url")[31] & 1)), Buffer.from(key.x,"base64url")]);
const body = Buffer.concat([compressed,Buffer.alloc(64,5),Buffer.from("800000001e000000","hex"),
  Buffer.from([0,1,2,3,4,1,2,3,4,5,6,7,8,9,10,11])]);
const input = bytes => ({ selection:bytes.toString("hex"),
  endorsement:sign("sha256",Buffer.concat([requestDomain,bytes]),owner.privateKey).toString("hex") });
const other = Buffer.from(body);
other[104]++;
if (process.argv[2]) {
  const {execFileSync} = await import("node:child_process");
  const token=execFileSync("gcloud",["auth","print-identity-token"],{encoding:"utf8"}).trim();
  const send=async (path,input)=>fetch(process.argv[2]+path,{
    method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
    body:JSON.stringify(input),redirect:"error",signal:AbortSignal.timeout(30000)});
  const post=bytes=>send("/v1/authorize",input(bytes));
  const responses=await Promise.all([post(body),post(other)]);
  assert.deepEqual(responses.map(r=>r.status).sort(),[200,409]);
  const winner=responses[0].status===200?body:other;
  const {readFileSync}=await import("node:fs");
  for (const response of [responses.find(r=>r.status===200),await post(winner),await send("/v1/recover",{publicKey:compressed.toString("hex"), endorsement:sign("sha256",Buffer.concat([recoveryDomain,compressed]),owner.privateKey).toString("hex")})]) {
    assert.equal(response.status,200);
    const receipt=await response.json();
    assert.equal(receipt.slhDsaSha2_128s.length,7856*2);
    assert.equal(receipt.selection,winner.toString("hex"));
    assert(verify("sha256",Buffer.concat([receiptDomain,winner]),readFileSync(new URL("../service/journal-public.pem",import.meta.url)),Buffer.from(receipt.signature,"hex")));
    if (process.env.PQSB_PUBLIC_VECTOR) {
      // Only public material from this synthetic concurrency test.
      const { writeFileSync }=await import("node:fs");
      writeFileSync(process.env.PQSB_PUBLIC_VECTOR,JSON.stringify(receipt)+"\n");
    }
  }
  console.log("Live journal accepted one winner, rejected the conflict, and issued valid receipts on retry.");
} else {
  let persisted, signatures=0;
  const storage={
    async createIfAbsent(_, value){persisted??=Buffer.from(value);},
    async read(){return persisted;}
  };
  const submit=(payload,signer=async()=>{signatures++;return {classical:Buffer.of(1),hashBased:Buffer.of(2)};})=>authorize(payload,storage,signer);
  await assert.rejects(submit({...input(body), endorsement:input(other).endorsement}),{status:403});
  assert.equal(persisted,undefined);
  await assert.rejects(submit(input(body), async()=>{throw new Error("KMS unavailable");}),/KMS unavailable/);
  const retry=await Promise.allSettled([submit(input(body)),submit(input(other))]);
  assert.equal(retry[0].status,"fulfilled");
  assert.equal(retry[1].reason.status,409);
  assert.equal(signatures,1);
  const read = {publicKey:compressed.toString("hex"), endorsement:sign("sha256",Buffer.concat([recoveryDomain,compressed]),owner.privateKey).toString("hex")};
  const receipt = await recover(read, storage, async()=>({classical:Buffer.of(1),hashBased:Buffer.of(2)}));
  assert.equal(receipt.selection,input(body).selection);
  await assert.rejects(recover({...read,endorsement:input(body).endorsement},storage,()=>assert.fail()),{status:403});
  console.log("Journal checks passed");
}
