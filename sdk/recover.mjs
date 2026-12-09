import { Buffer } from "buffer";
/** Recover the public selection and ask the same Ledger to verify the pinned
 * hash-based receipt. transport.send follows the LedgerJS APDU interface. */
export async function recoverJournal(transport, index, endpoint = "/api/v1/journal/recover") {
  if (!Number.isInteger(index) || index < 0 || index >= 2**31) throw new Error("Invalid vault index.");
  const id = Buffer.alloc(4);
  id.writeUInt32BE(index);
  const proof = await transport.send(0xe0,0x21,0,0,id);
  const pub = proof.subarray(0,33).toString("hex");
  const response = await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({publicKey:pub,endorsement:proof.subarray(33,-2).toString("hex")}),
    redirect:"error",signal:AbortSignal.timeout(25000)});
  if (response.status===404) return null;
  if (!response.ok) throw new Error("Journal recovery failed (HTTP "+response.status+").");
  const receipt = await response.json();
  if (!/^[0-9a-f]{242}$/.test(receipt.selection) || !receipt.selection.startsWith(pub) ||
      !/^[0-9a-f]{15712}$/.test(receipt.slhDsaSha2_128s)) throw new Error("Invalid journal receipt.");
  const data = Buffer.concat([id,Buffer.from(receipt.selection,"hex"),Buffer.from(receipt.slhDsaSha2_128s,"hex")]);
  for(let offset=0;offset<data.length;offset+=240) {
    const chunk=data.subarray(offset,offset+240);
    await transport.send(0xe0,0x22,offset===0?0:128,offset+chunk.length===data.length?1:0,chunk);
  }
  return receipt;
}
