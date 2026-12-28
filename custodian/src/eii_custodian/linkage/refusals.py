"""One refusal type and the closed set of reason names."""

from typing import NoReturn

REASONS = frozenset(
    {
        "AMBIGUOUS_BASIC_RATE",
        "AMBIGUOUS_REGISTRATION",
        "CONTRACT_MISMATCH",
        "CONTRACT_REFUSED",
        "DUPLICATE_ESTABLISHMENT_MONTH",
        "DUPLICATE_JOB_MONTH",
        "DUPLICATE_REGISTER_MONTH",
        "DUPLICATE_RESIDENT_MONTH",
        "FORBIDDEN_ATTRIBUTE",
        "HASH_MISMATCH",
        "HEADER_MISMATCH",
        "HEADER_OUTSIDE_SCHEMA",
        "IO_FAILURE",
        "LEGAL_ENTITY_ABSENT",
        "LINK_KEY_LENGTH",
        "LINKED_PAY_EMPTY",
        "MISSING_BUNDLE",
        "MISSING_MANIFEST",
        "MISSING_TABLE",
        "MONEY_TEXT",
        "OUTPUT_NOT_EMPTY",
        "PATH_OUTSIDE_BUNDLE",
        "PERIOD_SHAPE",
        "RAW_IDENTIFIER",
        "REGISTRATION_REPEATED",
        "REGISTER_STRUCTURE_ABSENT",
        "ROW_SHAPE",
        "SCHEMA_REJECTED",
        "TOKEN_LENGTH",
        "UNKEYED_HASH",
        "UNPAID_PAY_FILLED",
        "UNSHOWN_GROUP",
        "UNSHOWN_LEGAL_ENTITY",
        "WORKING_DAYS",
    }
)


_OUTSIDE = "linkage refusal reason is outside the closed set"


class LinkageRefusal(Exception):
    """Linkage stops for one named reason and writes nothing."""

    def __init__(self, reason: str) -> None:
        """Store the reason name and no other text."""
        if reason not in REASONS:
            raise ValueError(_OUTSIDE)
        self.reason = reason
        super().__init__(reason)


def raise_closed(reason: str) -> NoReturn:
    """Raise one closed reason with nothing chained to it.

    Called only after an ``except`` block has finished, so the new error has
    no ``__cause__`` and no ``__context__``.
    """
    error = LinkageRefusal(reason)
    error.__cause__ = None
    error.__context__ = None
    error.__suppress_context__ = True
    raise error


def raise_named(reason: str) -> NoReturn:
    """Raise a closed reason chosen by the caller, as a literal the scan can see."""
    if reason == "IO_FAILURE":
        raise_closed("IO_FAILURE")
    if reason == "ROW_SHAPE":
        raise_closed("ROW_SHAPE")
    if reason == "MISSING_MANIFEST":
        raise_closed("MISSING_MANIFEST")
    if reason == "OUTPUT_NOT_EMPTY":
        raise_closed("OUTPUT_NOT_EMPTY")
    raise_closed("SCHEMA_REJECTED")
