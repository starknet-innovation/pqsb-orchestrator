# PQSB Orchestrator

Mainnet-only orchestration for the optimized bare Legacy `k5-124b-cs` lock. The reference is [pqsb-optimization at d1208dc](https://github.com/orenyomtov/pqsb-optimization/tree/d1208dc97ca2e26502927505f06f608160c34643/bare_legacy).

The public web UI reads the Ledger app version via USB. `GET /api/v1/profile` reports the integration state. Funding and signing are disabled. The current Ledger release implements the SegWit Mode R protocol. It requires a separate Legacy protocol to create the script, verify the complete candidate and commit a single spend before releasing its scriptSig.

## Worker and proofs

The CUDA worker sweeps locktimes for a fixed sequence and two serialized public BASE SIGHASH_ALL prefixes. Each prefix ends immediately before locktime. The worker appends locktime and the four-byte sighash type, double-hashes both preimages and tests the doubled digest difference against the public Legacy scalar range. It returns first-slot candidates. For slots 1 through 4 it also enumerates bounded combinatorial ranks, removes the selected dummy signature pushes and tests the resulting digest. Full acceptance requires the device to match five distinct private scalars and eleven disjoint openings.

Upstream's PQLG batch contains signing scalars and the co-signing key. The worker accepts only the public prefix format. Only synthetic scalar fixtures belong in tests. No hosted component should request EXPORT_SCALARS.

Run `python3 tests/check.py` for the CPU build of the shared kernel and the independent hashlib oracle. Run `cd lean && lean PublicFilter.lean` for the modular interval implication and `lean SpendBinding.lean` for the one-selection state model. The proof assumes the profile's scalar bounds and the short-signature relation. Script semantics, the full forgery bound and compilation to CUDA are open obligations.

## Deployment

The GitHub workflow verifies the reference tests and proof, builds Linux images, and applies Terraform to Cloud Run in project `pqsb-orchestrator`, region `europe-west2`. GitHub obtains temporary credentials via a provider restricted to this repository's main deploy workflow. Bootstrap state and runtime state have separate GCS prefixes. Bootstrap IAM belongs to the project administrator. MARA Slipstream supplies fee rates at `/api/v1/miner/rates`. Runpod uses a dedicated endpoint and a digest-pinned public worker image. The aggregate GPU budget is USD 200. This release exposes no paid search operation to public API callers.

## Shared authorization journal

The private Cloud Run service `pqsb-spend-journal` accepts a vault-endorsed selection at `POST /v1/authorize`. Its immutable identity is the SHA256 of the compressed, per-vault Ledger co-signing public key. The 121-byte selection contains that public key (33), the locking script digest (32), the approved template digest (32), sequence and locktime (four bytes each, big endian), five distinct scalar indices and eleven distinct chain indices. The four chain subsets are ascending in groups of 2, 2, 4 and 3. Retries must present the identical selection.

GCS atomically creates the record with a generation-zero precondition. The journal identity can create and read records. It reads back the winner before requesting version-pinned P-256 and SLH-DSA-SHA2-128s signatures from Cloud KMS. A conflicting selection receives HTTP 409, including after a timeout or restart. A restored signer uses a separately domain-signed read at `POST /v1/recover`. Recovery returns the original selection and its cached receipts. The web UI obtains a read endorsement from the Ledger and sends the recovered selection and hash-based receipt back to the device for verification. The holder must also retain the exact public transaction template and signer nonce matching the stored digest.

The security assumption includes the journal implementation, its cloud administrators, and continued integrity of its storage and signing keys. The service uses a classical vault endorsement for admission. A compromise of this credential can deny availability by making a conflicting first reservation. Ledger-side release requires a valid hash-based receipt for the exact selection the device independently approved. The Lean history theorem in `lean/SpendBinding.lean` proves that after the first commitment, every accepted reservation in a serialized per-vault history agrees with it. Storage durability, cloud IAM, and firmware correctness are external assumptions. Mainnet funding and signing remain disabled during firmware integration.
