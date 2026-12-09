# PQSB Orchestrator

Mainnet-only orchestration for the optimized bare Legacy `k5-124b-cs` lock. The reference is [pqsb-optimization at d1208dc](https://github.com/orenyomtov/pqsb-optimization/tree/d1208dc97ca2e26502927505f06f608160c34643/bare_legacy).

The public web UI reads the Ledger app version via USB. `GET /api/v1/profile` reports the integration state. Funding and signing are disabled. The current Ledger release implements the SegWit Mode R protocol. It requires a separate Legacy protocol to create the script, verify the complete candidate and commit a single spend before releasing its scriptSig.

## Worker and proofs

The CUDA worker sweeps locktimes for a fixed sequence and two serialized public BASE SIGHASH_ALL prefixes. Each prefix ends immediately before locktime. The worker appends locktime and the four-byte sighash type, double-hashes both preimages and tests the doubled digest difference against the public Legacy scalar range. It returns first-slot candidates. For slots 1 through 4 it also enumerates bounded combinatorial ranks, removes the selected dummy signature pushes and tests the resulting digest. Full acceptance requires the device to match five distinct private scalars and eleven disjoint openings.

Upstream's PQLG batch contains signing scalars and the co-signing key. The worker accepts only the public prefix format. Only synthetic scalar fixtures belong in tests. No hosted component should request EXPORT_SCALARS.

Run `python3 tests/check.py` for the CPU build of the shared kernel and the independent hashlib oracle. Run `cd lean && lean PublicFilter.lean` for the modular interval implication and `lean SpendBinding.lean` for the one-selection state model. The proof assumes the profile's scalar bounds and the short-signature relation. Script semantics, the full forgery bound and compilation to CUDA are open obligations.

## Deployment

The GitHub workflow verifies the reference tests and proof, builds Linux images, and applies Terraform to Cloud Run in project `pqsb-orchestrator`, region `europe-west2`. GitHub obtains temporary credentials via a provider restricted to this repository's main deploy workflow. Bootstrap state and runtime state have separate GCS prefixes. Bootstrap IAM belongs to the project administrator. MARA Slipstream supplies fee rates at `/api/v1/miner/rates`. Runpod uses a dedicated endpoint and a digest-pinned public worker image. The aggregate GPU budget is USD 200. This release exposes no paid search operation to public API callers.
