"""Independent seed derivation; future streams cannot advance Part A streams."""

import hashlib
import json
import random

from eii_custodian.worldgen.employment.constants import PART_A_VERSION

RNG_STREAMS = (
    "establishment_ids",
    "legal_ids",
    "person_ids",
    "dormancy",
    "allocation",
    "nationality",
    "gender",
)


def seed_digest(seed: str, name: str) -> bytes:
    return hashlib.sha256(
        json.dumps(
            [PART_A_VERSION, seed, name], ensure_ascii=True, separators=(",", ":")
        ).encode()
    ).digest()


def stream(seed: str, name: str) -> random.Random:
    return random.Random(int.from_bytes(seed_digest(seed, name), "big"))
