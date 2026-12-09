"""Atomically reserve worst-case integer cents before dispatching one GPU job.

A reservation is never refunded automatically. An ambiguous dispatch burns its
reservation. The runtime budget object belongs to this project and endpoint.
"""
import json
import re
import subprocess
import uuid

CAP_CENTS = 20000
URI = "gs://pqsb-orchestrator-tfstate/gpu-budget/legacy124.json"


def gcloud(*args, data=None):
    return subprocess.run(["gcloud", "storage", *args], input=data, capture_output=True, text=True)


def reserve(cents):
    if type(cents) is not int or not 1 <= cents <= CAP_CENTS:
        raise ValueError("invalid reservation")
    ticket = str(uuid.uuid4())
    for _ in range(10):
        meta = gcloud("objects", "describe", URI, "--format=value(generation)")
        if meta.returncode == 0:
            generation = meta.stdout.strip()
            if not generation.isdecimal():
                raise RuntimeError("invalid budget generation")
            fetch = gcloud("cat", URI+"#"+generation)
            if fetch.returncode:
                raise RuntimeError("budget read failed")
            ledger = json.loads(fetch.stdout)
        elif re.search(r"HTTPError 404|404:|Not Found|matched no objects", meta.stderr, re.I):
            generation, ledger = "0", {}
        else:
            raise RuntimeError("budget state unavailable")
        if not isinstance(ledger, dict) or any(type(v) is not int or v < 1 for v in ledger.values()):
            raise RuntimeError("invalid budget state")
        if sum(ledger.values()) + cents > CAP_CENTS:
            raise ValueError("aggregate GPU limit exhausted")
        ledger[ticket] = cents
        result = gcloud("cp", "-", URI, "--if-generation-match="+generation, data=json.dumps(ledger))
        if not result.returncode:
            return ticket
        if not re.search(r"412|conditionNotMet", result.stderr):
            raise RuntimeError("budget write failed")
    raise RuntimeError("concurrent budget update")
