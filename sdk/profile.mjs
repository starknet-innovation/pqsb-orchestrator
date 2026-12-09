/** Read the protocol and operational capabilities of the orchestrator. */
export async function getProfile(url, { signal } = {}) {
  const response = await fetch(new URL("/api/v1/profile", url), { signal });
  if (!response.ok) throw new Error("Profile request failed with HTTP " + response.status);
  const profile = await response.json();
  if (profile.network !== "mainnet" || profile.profile !== "k5-124b-cs" || profile.signer !== "ledger") {
    throw new Error("Unexpected orchestrator profile");
  }
  return profile;
}
