"""Public CPU reference for the k5-124b-cs search prefilter."""

ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
RADIUS = (1 << 231) - 1
LOW = (1 << 239) - RADIUS
HIGH = (1 << 241) - 1 + RADIUS


def candidate(first_digest: bytes, second_digest: bytes) -> bool:
    """Check a pair of raw SHA256d digest bytes in Bitcoin signature byte order."""
    if len(first_digest) != 32 or len(second_digest) != 32:
        raise ValueError("two 32-byte digests required")
    first = int.from_bytes(first_digest, "big")
    second = int.from_bytes(second_digest, "big")
    delta = (2 * (first - second)) % ORDER
    return LOW <= min(delta, ORDER - delta) <= HIGH
