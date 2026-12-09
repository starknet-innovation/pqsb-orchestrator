"""Assemble the public Legacy-124 scriptSig after receipt-gated Ledger release.

Uses bare_legacy/legacy_compiler.py at the revision pinned in the mainnet
profile. The inputs are a public transaction, locking script, journal
selection and the seventeen witness elements released by the Ledger.
"""

import struct
from hashlib import sha256

import legacy_compiler as ref


def assemble(tx, script, selection, released):
    if (
        len(script) != 9937
        or len(selection) != 121
        or len(released) != 17
        or script[5:38] != selection[:33]
        or sha256(script).digest() != selection[33:65]
        or struct.pack(">II", tx.sequence, tx.locktime) != selection[97:105]
    ):
        raise ValueError("transaction or vault differs from approved selection")
    picks = list(selection[105:110])
    entries = selection[110:]
    subs = [list(entries[a:b]) for a, b in ((0, 2), (2, 4), (4, 8), (8, 11))]
    if (
        len(set(picks)) != 5
        or max(picks) >= 210
        or len(set(entries)) != 11
        or min(entries) < 1
        or max(entries) > 164
        or any(s != sorted(s) for s in subs)
    ):
        raise ValueError("invalid Legacy selection")
    # Use the upstream stack layout with only its public fields populated.
    layout = ref.LegacyK5Vault.__new__(ref.LegacyK5Vault)
    layout.name, layout.cosig, layout.order_mode = "k5-124b-cs", True, "none"
    layout.K, layout.N_main, layout.t = 164, 210, (2, 2, 4, 3)
    layout.D, layout.pad_len, layout.pre_drop_len = (57, 57, 57, 56, 56), 3, 13
    layout.pub, layout.J = script[5:38], ref.dummy_signatures(164)

    def commitment(offset):
        return script[offset : offset + 20]

    layout.scoms_main = [
        commitment(4503 - 21 * i - (12 if i >= 205 else 0)) for i in range(210)
    ]
    layout.coms = [commitment(9646 - 31 * i) for i in range(164)]
    reconstructed, separator, _, depths, _ = layout._layout((picks, subs))
    if reconstructed != script:
        raise ValueError("unexpected Legacy locking script")
    w = ref.strip_separators(script)
    v = ref.strip_separators(script[separator:])
    zw, zv = tx.legacy_digest(w), tx.legacy_digest(v)
    if not ref.ecdsa_verify(layout.pub, zw, released[16]):
        raise ValueError("invalid Ledger co-signature")
    items = {("cosig",): released[16]}
    opening = iter(released[5:16])
    for slot, pick in enumerate(picks):
        first, second = zv, zw
        if slot:
            first = zw if slot in (1, 3) else zv
            deleted = v
            for entry in subs[slot - 1]:
                deleted = ref.find_and_delete(deleted, layout.J[entry - 1])
            second = tx.legacy_digest(deleted)
            for k, entry in enumerate(subs[slot - 1]):
                items["open", slot, k] = next(opening)
                items["idx", slot, k] = ref.num(depths["idx", slot, k])
                items["pub", slot, k] = ref.dummy_key(layout.J[entry - 1], second)
        scalar_sig = released[slot]
        if ref.sha1(scalar_sig) != layout.scoms_main[pick]:
            raise ValueError("wrong Ledger scalar opening")
        _, scalar, _ = ref.parse_der_sig(scalar_sig)
        sign = ref.predicate_sign(first, second, scalar, layout.D[slot])
        pair = ref.predicate_items(first, second, scalar, sign) if sign else None
        if pair is None:
            raise ValueError("invalid short-signature predicate")
        items["S", slot] = scalar_sig
        items["T", slot], items["A", slot], items["B", slot] = pair
        items["mi", slot] = ref.num(depths["mi", slot])
    unlock = b"".join(
        items[k] if k[0] in ("idx", "mi") else ref.push(items[k])
        for k in layout.witness_labels()
    )
    import copy

    check = copy.copy(tx)
    check.script_sig = unlock
    ok, reason, *_ = ref.eval_legacy_vm(check, script)
    if not ok:
        raise ValueError(f"assembled script failed verification: {reason}")
    return unlock
