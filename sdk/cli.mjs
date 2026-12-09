#!/usr/bin/env node
import { getProfile } from "./profile.mjs";
const [command, url] = process.argv.slice(2);
if (command !== "profile" || !url) {
  console.error("Usage: node sdk/cli.mjs profile <orchestrator-url>");
  process.exitCode = 2;
} else {
  console.log(JSON.stringify(await getProfile(url), null, 2));
}
