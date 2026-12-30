"""All that the address proof can say: the exit numbers of its child, as a closed list.

This is the only module that the test process and the child share. It holds no raw value.
"""

from __future__ import annotations

from enum import Enum, unique


@unique
class Code(Enum):
    """One member for each check; its value is the exit number of the child."""

    # The child itself. An exit of 0 is no answer: a proof says HELD.
    HELD = 10
    UNEXPECTED = 11
    PRINTED = 12
    # Makers of raw values, called by the checks.
    NEEDLES = 13
    TABLES = 14
    LABEL = 15
    # What a build left, by side.
    LEFT_PRINTED_RAW = 16
    LEFT_HOLDS_RAW = 17
    LEFT_ODD_ENTRY = 18
    LEFT_OUTSIDE = 19
    LEFT_QUIET = 20
    LEFT_RECEIPT_REFUSED = 21
    LEFT_FAILED = 22
    LEFT_PRINTED = 23
    LEFT_RECEIPT = 24
    RIGHT_PRINTED_RAW = 25
    RIGHT_HOLDS_RAW = 26
    RIGHT_ODD_ENTRY = 27
    RIGHT_OUTSIDE = 28
    RIGHT_QUIET = 29
    RIGHT_RECEIPT_REFUSED = 30
    RIGHT_FAILED = 31
    RIGHT_PRINTED = 32
    RIGHT_RECEIPT = 33
    # T1.
    T1_LEFT_NAMES = 34
    T1_RIGHT_NAMES = 35
    T1_LINK_COUNT = 36
    T1_SWAP_COUNT = 37
    T1_COMPARISON = 38
    T1_HASHED_NAMES = 39
    T1_EVIDENCE = 40
    # T2.
    T2_NEIGHBOUR_COUNT = 41
    T2_NEIGHBOUR_STORED = 42
    T2_BORDER_COUNT = 43
    T2_BORDER_OWNER = 44
    T2_BORDER_STATUS = 45
    T2_BORDER_01 = 46
    T2_BORDER_02 = 47
    T2_BORDER_03 = 48
    T2_BORDER_04 = 49
    T2_BORDER_05 = 50
    T2_BORDER_06 = 51
    T2_BORDER_07 = 52
    T2_BORDER_08 = 53
    T2_BORDER_09 = 54
    T2_BORDER_10 = 55
    T2_BORDER_11 = 56
    T2_BORDER_12 = 57
    T2_TABLE_POINTS = 58
    T2_TABLE_ROWS = 59
    T2_TABLE_OWNER = 60
    T2_TABLE_CELLS = 61
    # T3.
    T3_CHANGED_FILES = 62
    T3_COMPARISON = 63
    T3_EVIDENCE = 64
    # T4.
    T4_ROW_COUNT = 65
    T4_UNRESOLVED_COUNT = 66
    T4_UNRESOLVED_PEOPLE = 67
    T4_UNKNOWN_CELL = 68
    T4_AMBIGUOUS_CELL = 69
    T4_RESOLVED_STATUS = 70
    T4_RESOLVED_CELL = 71
    T4_RESOLVED_SHARE = 72
    T4_MATCHED = 73
    T4_AMBIGUOUS = 74
    T4_UNRESOLVED = 75
    T4_COMPARISON = 76
    # T5.
    T5_COMPARISON = 77
    T5_SURFACES = 78
    T5_PROOF_TOKEN = 79
    T5_PROOF_LETTERS = 80
    T5_PROOF_LONGITUDE = 81
    T5_PROOF_UNKNOWN = 82
    T5_PROOF_UNKNOWN_LETTERS = 83
    # T6 and T7, the controls of the design.
    T6_PARENT = 84
    T6_PLANT = 85
    T6_OWN_CHECK = 86
    T6_SHARED_CODE = 87
    T7_SHUT_RAW = 88
    T7_SHUT_EXIT = 89
    T7_SHUT_CODES = 90
    T7_SHUT_COUNT = 91
    T7_SECOND_BUILD = 92
    T7_OPEN_SILENT = 93


# Any other number, a signal or a time limit is read as UNEXPECTED.
EXITS = {code.value: code for code in Code}
