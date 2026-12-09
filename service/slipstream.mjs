const keys = ["market_rate", "slipstream_rate", "effective_rate", "submit_fee_rate"];
let cached, pending;

export async function rates() {
  if (cached && Date.now() - cached.at < 60_000) return cached.value;
  pending ??= fetch("https://slipstream.mara.com/api/rates", {
    signal: AbortSignal.timeout(8000), redirect: "error",
  }).then(async response => {
    if (!response.ok) throw new Error("Miner rates unavailable");
    const result = await response.json();
    if (keys.some(key => !Number.isFinite(result[key]) || result[key] < 0))
      throw new Error("Invalid miner rates");
    const value = Object.fromEntries(keys.map(key => [key, result[key]]));
    cached = {at: Date.now(), value};
    return value;
  }).finally(() => { pending = undefined; });
  return pending;
}
