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
