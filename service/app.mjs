import { createServer } from "node:http";
import { readFile } from "node:fs/promises";

import { rates } from "./slipstream.mjs";

const files = new Map([
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/style.css", ["style.css", "text/css"]],
  ["/bundle.js", ["bundle.js", "text/javascript"]],
]);
const profile = {
  network: "mainnet", profile: "k5-124b-cs", signer: "ledger", relay: "MARA Slipstream",
  upstream: "d1208dc97ca2e26502927505f06f608160c34643",
  fundingEnabled: false, signingEnabled: false,
};
createServer(async (req, res) => {
  res.setHeader("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'");
  res.setHeader("X-Content-Type-Options", "nosniff");
  if (req.url === "/api/v1/journal/recover" && req.method === "POST") {
    res.setHeader("Cache-Control","no-store");
    let n=0, chunks=[];
    try {
      for await (const chunk of req) {
        n+=chunk.length;
        if (n>512) {res.writeHead(413).end();return;}
        chunks.push(chunk);
      }
      const payload=Buffer.concat(chunks).toString();
      let input;
      try {input=JSON.parse(payload);} catch {res.writeHead(400).end();return;}
      if (!input || Object.keys(input).sort().join(",")!=="endorsement,publicKey" ||
          !/^(?:02|03)[0-9a-f]{64}$/.test(input.publicKey) || !/^(?:[0-9a-f]{2}){8,72}$/.test(input.endorsement)) {
        res.writeHead(400).end();return;
      }
      const target=process.env.JOURNAL_URL;
      const metadata="http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=";
      const identity=await fetch(metadata+encodeURIComponent(target), {headers:{"Metadata-Flavor":"Google"},redirect:"error",signal:AbortSignal.timeout(3000)});
      if (!identity.ok) throw new Error("Cloud identity unavailable");
      const reply=await fetch(target+"/v1/recover",{method:"POST",headers:{Authorization:"Bearer "+await identity.text(),"Content-Type":"application/json"},
        body:payload,redirect:"error",signal:AbortSignal.timeout(15000)});
      if(!reply.ok) {res.writeHead([400,403,404].includes(reply.status)?reply.status:503).end();return;}
      res.writeHead(200,{"Content-Type":"application/json"}).end(await reply.text());
    } catch {res.writeHead(503).end();}
    return;
  }
  if (req.method !== "GET") { res.writeHead(405, {Allow:"GET"}).end(); return; }
  if (req.url === "/api/v1/profile") {
    res.writeHead(200, {"Content-Type":"application/json"}).end(JSON.stringify(profile)); return;
  }
  if (req.url === "/api/v1/miner/rates") {
    try {
      const result = await rates();
      res.writeHead(200, {"Content-Type":"application/json"}).end(JSON.stringify(result));
    } catch { res.writeHead(503).end(); }
    return;
  }
  const asset = files.get(req.url);
  if (!asset) { res.writeHead(404).end(); return; }
  try {
    const bytes = await readFile(new URL("../web/" + asset[0], import.meta.url));
    res.writeHead(200, {"Content-Type":asset[1]}).end(bytes);
  } catch { res.writeHead(500).end(); }
}).listen(Number(process.env.PORT || 8080), "0.0.0.0");
