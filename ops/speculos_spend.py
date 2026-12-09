"""Rehearse or prepare a mainnet deposit and withdrawal with a local Speculos signer.

The signer must already be running. This tool has no seed interface and never
broadcasts. Its JSON output contains signed transactions; retain it for retries.
Use the pinned upstream bare_legacy directory on PYTHONPATH.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import legacy_compiler as btc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk"))
from legacy_unlock import assemble

JOURNAL = "https://pqsb-spend-journal-jdw4hhxguq-nw.a.run.app"
SPECULOS = f"http://127.0.0.1:{int(os.environ.get('SPECULOS_PORT', 5089))}"


def request(url, data=None, headers=None):
    raw = None if data is None else json.dumps(data).encode()
    req = Request(
        url, data=raw, headers={"Content-Type": "application/json", **(headers or {})}
    )
    with urlopen(req, timeout=120) as reply:
        return json.load(reply)


def command(ins, data, p1=0, p2=0, allowed=(0x9000,)):
    wire = bytes([0xE0, ins, p1, p2, len(data)]) + data
    response = bytes.fromhex(request(SPECULOS + "/apdu", {"data": wire.hex()})["data"])
    status = int.from_bytes(response[-2:], "big")
    if status not in allowed:
        raise ValueError(f"Ledger instruction {ins:02x} returned {status:04x}")
    return response[:-2], status


def approve(ins, data, *required):
    with concurrent.futures.ThreadPoolExecutor() as pool:
        result = pool.submit(command, ins, data)
        seen = []
        values = []
        for i in range(500):
            if result.done():
                break
            page = request(SPECULOS + "/events?currentscreenonly=true")
            labels = [e["text"] for e in page["events"] if "text" in e]
            seen.extend(labels)
            if labels:
                values.extend(labels[1:])
            if os.environ.get("PQSB_REVIEW_TRACE"):
                print(labels, file=sys.stderr, flush=True)
            if "Approve" in labels:
                joined = "".join(seen).replace(" ", "").replace("\n", "")
                # Nano paginates long addresses; screen lines can repeat across
                # polling intervals. Check the review title here and separately
                # validate the signed tx bytes and the complete output address.
                if any(
                    text.replace(" ", "") not in joined
                    and text.replace(" ", "") not in "".join(values).replace(" ", "")
                    for text in required
                ):
                    request(SPECULOS + "/button/right", {"action": "press-and-release"})
                    request(SPECULOS + "/button/both", {"action": "press-and-release"})
                    raise ValueError("unexpected review screen")
                request(SPECULOS + "/button/both", {"action": "press-and-release"})
                break
            if labels and i:
                request(SPECULOS + "/button/right", {"action": "press-and-release"})
            time.sleep(0.15)
        return result.result(timeout=120)[0]


def destination(address):
    hrp, data = address.rsplit("1", 1)
    digits = ["qpzry9x8gf2tvdw0s3jn54khce6mua7l".index(c) for c in data]
    if hrp != "bc" or digits[0] not in (0, 1):
        raise ValueError("unsupported mainnet address")
    check = 1
    for d in [3, 3, 0, 2, 3, *digits]:
        top = check >> 25
        check = ((check & 0x1FFFFFF) << 5) ^ d
        for bit, gen in enumerate(
            (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
        ):
            if (top >> bit) & 1:
                check ^= gen
    version = digits[0]
    bits = "".join(f"{d:05b}" for d in digits[1:-6])
    n = 20 if version == 0 else 32
    if (
        check != (1 if version == 0 else 0x2BC830A3)
        or len(bits) // 8 != n
        or len(bits) % 8 >= 5
        or "1" in bits[8 * n :]
    ):
        raise ValueError("invalid mainnet destination")
    program = int(bits[: 8 * n], 2).to_bytes(n, "big")
    return program, bytes([0 if version == 0 else 0x51, n]) + program


def verify(binary, spk, amount, raw, damage=False):
    variants = [raw]
    if damage:
        variants.append(raw[:-1] + bytes([raw[-1] ^ 1]))
    lines = "".join(f"{spk.hex()} {amount} {v.hex()} 0\n" for v in variants)
    verdict = subprocess.check_output([binary], input=lines, text=True).split()
    if verdict != (["1", "0"] if damage else ["1"]):
        raise ValueError(
            "Bitcoin Core rejected the transaction or accepted its mutation"
        )


def solve(binary, tx, script):
    def prefix(code):
        return (
            tx.head_bytes()
            + btc.varint(len(code))
            + code
            + struct.pack("<I", tx.sequence)
            + tx.outs_bytes()
        )

    with tempfile.TemporaryDirectory() as work:
        w, v = [Path(work) / name for name in ("w", "v")]
        w.write_bytes(prefix(btc.strip_separators(script)))
        v.write_bytes(prefix(script[85:]))
        process = subprocess.Popen([binary, w, v], stdout=subprocess.PIPE)
        try:
            while True:
                head = process.stdout.read(12)
                if len(head) != 12:
                    raise RuntimeError("public search exhausted")
                seq, lt, count = struct.unpack(">III", head)
                if not 0 < count < 10000:
                    raise ValueError("invalid public search frame")
                hints = process.stdout.read(13 * count)
                if len(hints) != 13 * count:
                    raise ValueError("truncated public search frame")
                command(0x26, b"\x00" + head[:8])
                for i in range(0, len(hints), 234):
                    command(0x26, b"\x01" + hints[i : i + 234])
                proof, sw = command(0x26, b"\x02", allowed=(0x9000, 0x6A80))
                if sw == 0x9000:
                    tx.sequence, tx.locktime = seq, lt
                    return proof
        finally:
            process.terminate()
            process.wait()


def receive(index):
    answer = approve(0x27, b"\x00" + index, "Receive")
    public, address = answer[:33], answer[33:].decode("ascii")
    program, script = destination(address)
    if program != btc.hash160(public):
        raise ValueError("unexpected staging key")
    return address, script


def existing_selection(index):
    proof = approve(0x21, index, "Recover")
    try:
        record = request(
            "https://pqsb-orchestrator-jdw4hhxguq-nw.a.run.app/api/v1/journal/recover",
            {"publicKey": proof[:33].hex(), "endorsement": proof[33:].hex()},
        )
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    return bytes.fromhex(record["selection"])


def prepare(a):
    index = a.index.to_bytes(4, "big")
    if (
        not 0
        < a.withdraw_fee
        < a.input_sats - a.fund_fee
        < a.input_sats
        <= 2100000000000000
    ):
        raise ValueError("amounts must cover both fees")
    if a.output.exists():
        raise FileExistsError("signed transaction file already exists")
    staging, stage_script = receive(index)
    if a.live_input:
        coins = request("https://mempool.space/api/address/" + staging + "/utxo")
        if not any(
            c["txid"] == a.txid
            and c["vout"] == a.vout
            and c["value"] == a.input_sats
            and c["status"]["confirmed"]
            for c in coins
        ):
            raise ValueError("confirmed staging UTXO and amount did not match")
    previous = existing_selection(index)
    prev = bytes.fromhex(a.txid)[::-1] + struct.pack("<I", a.vout)
    if len(prev) != 36:
        raise ValueError("invalid funding input")
    deposit = a.input_sats - a.fund_fee
    value = deposit - a.withdraw_fee
    dest, spk = destination(a.destination)
    script = b"".join(
        command(0x20, index + i.to_bytes(2, "big"))[0] for i in range(0, 9937, 250)
    )
    if len(script) != 9937:
        raise ValueError("incomplete locking script")
    funding = approve(
        0x27,
        b"\x01" + index + prev + struct.pack("<QQ", a.input_sats, deposit),
        "Deposit",
        str(deposit) + " sats",
        str(a.fund_fee) + " sats",
    )
    txid, key, sig = funding[:32], funding[32:65], funding[65:]
    body = (
        b"\x01"
        + prev
        + b"\x00"
        + struct.pack("<IBQ", 0xFFFFFFFE, 1, deposit)
        + btc.varint(len(script))
        + script
    )
    version = struct.pack("<I", 2)
    locktime = bytes(4)
    if btc.hash256(version + body + locktime) != txid:
        raise ValueError("funding txid differs from signer")
    signed_funding = (
        version
        + b"\x00\x01"
        + body
        + bytes([2, len(sig)])
        + sig
        + bytes([33])
        + key
        + locktime
    )
    verify(a.verifier, stage_script, a.input_sats, signed_funding, True)
    reviewed = approve(
        0x23,
        index + prev + struct.pack("<IIQQ", 0xFFFFFFFE, 0, deposit, value) + dest,
        "Withdraw",
        a.destination,
        str(value) + " sats",
        str(a.withdraw_fee) + " sats",
    )
    if len(reviewed) != 64 or reviewed[:32] != txid:
        raise ValueError("signer reviewed a different deposit")
    tx = btc.LegacyTx(
        txid[::-1].hex(),
        0,
        1 << 31,
        500000000,
        [(value, spk), (0, b"\x6a\x20" + reviewed[32:])],
    )
    if previous is None:
        proof = solve(a.finder, tx, script)
    else:
        candidate = previous[97:105] + previous[110:]
        tx.sequence, tx.locktime = struct.unpack(">II", candidate[:8])
        proof, _ = command(0x24, candidate)
        if proof[:121] != previous:
            raise ValueError("vault is bound to another withdrawal")
    selection, endorsement = proof[:121], proof[121:]
    if command(0x25, b"\0", allowed=(0x6982,))[1] != 0x6982:
        raise RuntimeError("release before receipt")
    token = subprocess.check_output(
        ["gcloud", "auth", "print-identity-token"], text=True
    ).strip()
    receipt = request(
        JOURNAL + "/v1/authorize",
        {"selection": selection.hex(), "endorsement": endorsement.hex()},
        {"Authorization": "Bearer " + token},
    )
    if receipt["selection"] != selection.hex():
        raise ValueError("journal returned a different spend")
    frame = index + selection + bytes.fromhex(receipt["slhDsaSha2_128s"])
    for pos in range(0, len(frame), 240):
        chunk = frame[pos : pos + 240]
        command(0x22, chunk, 0 if not pos else 128, int(pos + len(chunk) == len(frame)))
    witness = [command(0x25, bytes([i]))[0] for i in range(17)]
    tx.script_sig = assemble(tx, script, selection, witness)
    raw = tx.serialize()
    verify(a.verifier, script, deposit, raw, True)
    bundle = {
        "staging": staging,
        "input_txid": a.txid,
        "input_vout": a.vout,
        "input_sats": a.input_sats,
        "funding_id": txid[::-1].hex(),
        "funding": signed_funding.hex(),
        "funding_fee": a.fund_fee,
        "withdrawal_id": tx.txid(),
        "withdrawal": raw.hex(),
        "withdrawal_fee": a.withdraw_fee,
        "destination": a.destination,
        "return_sats": value,
        "selection": selection.hex(),
    }
    with os.fdopen(
        os.open(a.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        json.dump(bundle, f)
        f.flush()
        os.fsync(f.fileno())
    print(
        "Both signed inputs passed Bitcoin Core. Withdrawal returns",
        value,
        "sats.",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", required=True, type=int)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("receive")
    p = sub.add_parser("prepare")
    for option in ("txid", "destination", "finder", "verifier"):
        p.add_argument("--" + option, required=True)
    for option in ("vout", "input-sats", "fund-fee", "withdraw-fee"):
        p.add_argument("--" + option, type=int, required=True)
    p.add_argument("--live-input", action="store_true")
    p.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.index < 2**31:
        parser.error("invalid vault index")
    if args.action == "receive":
        print(receive(args.index.to_bytes(4, "big"))[0])
    else:
        prepare(args)
