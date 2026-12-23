#!/usr/bin/env python3
"""Entrypoint for the Nanas Steady Basket entry.

The grader sandbox runs this file with no network and no secrets. Its one
job is to hand the bind-by-receipt file to the scorer: copy PREDICTED.json
from the repository mount to /output/PREDICTED.json, after checking the
file really is the bind file we expect (handle, resting bind order and
signed receipt all present) so a corrupt or truncated copy fails loudly
here instead of silently scoring zero.
"""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

# In the sandbox the repo is mounted at /bot; when run locally for a smoke
# test the file sits next to this script or in the working directory.
CANDIDATE_DIRS = [Path("/bot"), Path(__file__).resolve().parent, Path.cwd()]
OUTPUT_PATH = Path("/output/PREDICTED.json")
EXPECTED_HANDLE = "nanas-steady-basket"
EXPECTED_BIND_PREFIX = "mf1:"


def find_bind_file() -> Path:
    """Return the first PREDICTED.json found in a candidate directory."""
    for directory in CANDIDATE_DIRS:
        candidate = directory / "PREDICTED.json"
        if candidate.is_file():
            return candidate
    searched = ", ".join(str(d) for d in CANDIDATE_DIRS)
    raise FileNotFoundError(f"PREDICTED.json not found in any of: {searched}")


def validate_bind_file(path: Path) -> dict:
    """Parse the bind file and sanity-check the fields the scorer needs."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    handle = payload.get("handle")
    if handle != EXPECTED_HANDLE:
        raise ValueError(f"unexpected agent handle: {handle!r}")
    order = payload.get("order") or {}
    client_order_id = str(order.get("client_order_id", ""))
    if not client_order_id.startswith(EXPECTED_BIND_PREFIX):
        raise ValueError(f"bind order nonce missing mf1: prefix: {client_order_id!r}")
    receipt = payload.get("receipt") or {}
    if not receipt.get("signature"):
        raise ValueError("bind receipt carries no signature")
    return payload


def copy_atomically(source: Path, destination: Path) -> str:
    """Copy via a sibling temp file, verify the bytes, then rename in place.

    Returns the sha256 of the copied content so the log line proves exactly
    which bind file the scorer will read.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_suffix(".tmp")
    shutil.copyfile(source, staging)
    digest = hashlib.sha256(staging.read_bytes()).hexdigest()
    if digest != hashlib.sha256(source.read_bytes()).hexdigest():
        staging.unlink(missing_ok=True)
        raise IOError("copied bind file does not match the source bytes")
    os.replace(staging, destination)
    return digest


def main() -> int:
    source = find_bind_file()
    payload = validate_bind_file(source)
    digest = copy_atomically(source, OUTPUT_PATH)
    order = payload["order"]
    print(
        "copied bind file for "
        f"{payload['handle']} (order {order.get('id', '?')}, "
        f"status {order.get('status', '?')}) "
        f"from {source} to {OUTPUT_PATH} (sha256 {digest[:12]}...)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
