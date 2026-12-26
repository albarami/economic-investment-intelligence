"""Independent establishment-to-number map from invented register companies."""

from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping


def stock_register_keys(registers: RegisterInputs, seed: str) -> dict[str, str]:
    identifiers = identifier_mapping(registers, seed)
    return {
        identifiers[row.source + ":" + row.key][0]: row.key for row in registers.rows
    }
