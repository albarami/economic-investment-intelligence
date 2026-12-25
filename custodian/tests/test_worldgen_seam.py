"""Identifiers, named streams and the seeded bytes of this library."""

import pytest

from eii_custodian.conformance.identifiers import classify
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream


def test_identifier_forms_and_continuation():
    for kind in ("E", "L", "G", "P"):
        sequence = IdentifierSequence("SYN-seed", kind)
        values = [sequence.next() for _ in range(130)]
        assert len(set(values)) == len(values)
        assert all(classify(kind, value) is None for value in values)
        state = sequence.state()
        resumed = IdentifierSequence("SYN-seed", kind, state)
        assert resumed.next() == sequence.next()
        assert values == [IdentifierSequence("SYN-seed", kind).next(), *values[1:]]


def test_stream_independence():
    left = stream("SYN-seed", "allocation")
    expected = [left.randrange(1000) for _ in range(20)]
    stream("SYN-seed", "future").randrange(1000)
    right = stream("SYN-seed", "allocation")
    assert expected == [right.randrange(1000) for _ in range(20)]
    assert expected != [
        stream("SYN-other", "allocation").randrange(1000) for _ in range(20)
    ]


def test_unknown_identifier_kind_is_refused():
    with pytest.raises(WorldRefusal) as caught:
        IdentifierSequence("SYN-seed", "X")
    assert str(caught.value) == "identifier_kind"


def test_invalid_continuation_and_exhaustion():
    seq = IdentifierSequence("SYN-seed", "E")
    state = seq.state()
    for key, value in [
        ("counter", -1),
        ("counter", True),
        ("kind", "P"),
        ("version", "other"),
        ("seed_hash", "bad"),
    ]:
        with pytest.raises(WorldRefusal) as caught:
            IdentifierSequence("SYN-seed", "E", {**state, key: value})
        assert str(caught.value) == "invalid_continuation"
    final = {**state, "counter": seq.domain}
    with pytest.raises(ValueError, match="depleted_domain"):
        IdentifierSequence("SYN-seed", "E", final).next()


def test_required_stream_names_are_distinct():
    from eii_custodian.worldgen.employment.streams import RNG_STREAMS

    names = (
        "establishment_ids",
        "legal_ids",
        "person_ids",
        "dormancy",
        "allocation",
        "nationality",
    )
    assert RNG_STREAMS == names
    draws = [
        tuple(stream("SYN-seed", name).getrandbits(128) for _ in range(3))
        for name in names
    ]
    assert len(set(draws)) == len(names)


def test_seeded_bytes_of_identifiers_and_streams():
    """Hold the first and second identifier of each kind, and each stream's first draw."""
    seed = "SYN-seed"
    expected_ids = {
        "E": ("SYN-E-7MQE8B", "SYN-E-XVEP5D"),
        "L": ("SYN-L-KX3R3R", "SYN-L-3PQ883"),
        "G": ("SYN-G-AFZY8Q", "SYN-G-P3120D"),
        "P": ("SYN-P-7WVJ2T3C", "SYN-P-P25WN42Q"),
    }
    for kind, (first, second) in expected_ids.items():
        sequence = IdentifierSequence(seed, kind)
        assert sequence.next() == first
        assert sequence.next() == second
    expected_draws = {
        "establishment_ids": 761183,
        "legal_ids": 388037,
        "person_ids": 607551,
        "dormancy": 207739,
        "allocation": 930259,
        "nationality": 287721,
    }
    for name, draw in expected_draws.items():
        assert stream(seed, name).randrange(1_000_000) == draw
