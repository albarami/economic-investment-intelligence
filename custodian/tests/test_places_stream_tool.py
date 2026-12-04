"""T/C/M: old-path oracle and publication guard, invented caches only."""

from __future__ import annotations

import dataclasses
import sys
from collections.abc import Mapping
from unittest.mock import patch

from scripts.tests.test_review_place_keys import (
    BOUNDARY,
    FLAGSHIP,
    GAZETTEER,
    World,
    building,
    keys_tool,
    place,
    spec,
)

from eii_custodian.publicdata.places import read
from eii_custodian.publicdata.places.review import load_attribution


def old_fates(places, boundary, licences):
    """Unchanged base's consumer path, the explicit old-path oracle."""
    stored = frozenset(
        keys_tool.h3.str_to_int(
            keys_tool.h3.latlng_to_cell(float(raw.lat), float(raw.lon), 9)
        )
        for raw in places
    )
    fates, kept = {}, []
    for raw in places:
        excluded = {}
        value = keys_tool._keep(raw, boundary, stored, licences, {}, excluded, [])
        fates[raw.place_id] = (
            f"excluded_by_keep_{next(iter(excluded))}" if value is None else "ok"
        )
        if value is not None:
            kept.append(value)
    for survivor in keys_tool.resolve_duplicates(kept, frozenset(), {}).places:
        for dropped in survivor.merged_ids.split(";"):
            if dropped:
                fates[dropped] = "duplicate_dropped"
    return fates


def retained_bytes(value, seen=None):
    """Deep owned Python bytes; shared objects counted once, types excluded."""
    if seen is None:
        seen = set()
    if id(value) in seen:
        return 0
    seen.add(id(value))
    size = sys.getsizeof(value)
    if dataclasses.is_dataclass(value):
        if hasattr(value, "__dict__"):
            size += sys.getsizeof(vars(value))
        children = [getattr(value, field.name) for field in dataclasses.fields(value)]
    elif isinstance(value, Mapping):
        children = [item for pair in value.items() for item in pair]
    elif isinstance(value, (tuple, list)):
        children = value
    else:
        children = ()
    return size + sum(retained_bytes(child, seen) for child in children)


class StreamWorld(World):
    def world(self):
        rows = [
            place("SYN-KEEP", 51.1, 25.1, "Syn Quarter", arabic="تجريبي"),
            place("SYN-OUT", 10, 20, "Syn Outside"),
            place("SYN-DUP-A", 51.2, 25.2, "Syn Duplicate", confidence=0.9),
            place("SYN-DUP-B", 51.200001, 25.2, "Syn Duplicate", confidence=0.8),
        ]
        for i, changes in enumerate(
            (
                {"sources": []},
                {
                    "sources": [
                        {"property": "", "dataset": "syn-source", "license": None}
                    ]
                    * 2
                },
                {"confidence": 1.1},
                {"confidence": None},
                {"names": {"primary": "", "common": {}}},
                {"basic_category": ""},
                {"sources": [{"property": "", "dataset": "", "license": None}]},
                {
                    "sources": [
                        {"property": "", "dataset": "OpenStreetMap", "license": None}
                    ]
                },
                {
                    "sources": [
                        {"property": "", "dataset": "syn-unreviewed", "license": None}
                    ]
                },
            )
        ):
            row = place(f"SYN-EX-{i}", 51.3, 25.3, f"Syn Excluded {i}")
            row.update(changes)
            rows.append(row)
        self.cache_places(rows)
        self.cache_buildings(0, [building("SYN-B", 51.09, 25.09, 0.03)])
        self.review_files(
            flagship=[spec("building:0", "Syn Quarter")],
            gazetteer=[
                spec("landmark:0", "Syn Quarter"),
                spec(
                    "landmark:1",
                    "Syn Area",
                    source_id="bnd_hdx.district",
                    members=["SYN-D"],
                    member_reason="invented district",
                ),
            ],
        )

    def loaded(self):
        return keys_tool.load_inputs(
            self.cache,
            tuple(self.registry.values()),
            BOUNDARY,
            "ar",
            load_attribution(self.review / keys_tool.ATTRIBUTION, None)[1],
        )

    def base_inputs(self, current):
        path, _receipt = keys_tool._place_from_registry(
            self.cache, tuple(self.registry.values())
        )
        rows = read.read_place_file(path, "ar")
        licences = load_attribution(self.review / keys_tool.ATTRIBUTION, None)[1]
        return dataclasses.replace(
            current, places=rows, fates=old_fates(rows, BOUNDARY, licences)
        )

    def bytes(self):
        return {
            name: (self.review / name).read_bytes() for name in (FLAGSHIP, GAZETTEER)
        }

    def test_t_tool_bytes_and_fates(self):
        self.world()
        current = self.loaded()
        base = self.base_inputs(current)
        fields = ("place_id", "name", "name_ar", "category", "lon", "lat")
        self.assertEqual(current.fates, base.fates)
        self.assertEqual(
            [tuple(getattr(row, key) for key in fields) for row in current.places],
            [tuple(getattr(row, key) for key in fields) for row in base.places],
        )
        original = self.bytes()
        for argv in ((), ("--check",)):
            with patch.object(keys_tool, "load_inputs", return_value=base):
                expected = self.run_tool(*argv), self.bytes()
            for name, body in original.items():
                (self.review / name).write_bytes(body)
            actual = self.run_tool(*argv), self.bytes()
            self.assertEqual(actual, expected)
            # After fill, --check exercises filled rows on both paths.
            original = self.bytes()

    def test_m_caller_retains_less(self):
        self.world()
        self.cache_places(
            [place(f"SYN-M-{i}", 10, 20, f"Syn Memory {i}") for i in range(4096)]
        )
        current = self.loaded()
        base = self.base_inputs(current)
        new_bytes, base_bytes = (
            retained_bytes(current.places),
            retained_bytes(base.places),
        )
        print(
            {
                "places": len(current.places),
                "new_bytes_per_place": new_bytes / len(current.places),
                "base_bytes_per_place": base_bytes / len(base.places),
            }
        )
        self.assertLess(new_bytes, base_bytes)
        self.assertEqual(
            tuple(field.name for field in dataclasses.fields(current.places[0])),
            ("place_id", "name", "name_ar", "category", "lon", "lat"),
        )
        self.assertFalse(hasattr(current.places[0], "__dict__"))

    def test_c_main_never_publishes_changed_read(self):
        self.world()
        self.assertTrue(
            hasattr(read, "stream_place_file"),
            "validate-first streaming reader is required",
        )
        source = read._source_rows
        for argv in ((), ("--check",)):
            calls = 0

            def changing(path, names):
                nonlocal calls
                if names == read._PLACE_COLUMNS:
                    calls += 1
                for raw in source(path, names):
                    yield (
                        ("SYN-CHANGED", *raw[1:])
                        if names == read._PLACE_COLUMNS and calls == 2
                        else raw
                    )

            before = self.bytes()
            with patch.object(read, "_source_rows", changing):
                self.assertEqual(
                    self.run_tool(*argv), (2, "REFUSED changed_between_passes\n")
                )
            self.assertEqual(self.bytes(), before)

    def test_r2_main_never_publishes_failed_read(self):
        from custodian.tests.fixtures.places.invented import place_row, write_places

        self.world()
        source = read._source_rows
        for fault in ("schema", "decode"):
            for argv in ((), ("--check",)):
                with self.subTest(fault=fault, argv=argv):
                    calls = 0
                    originals = {}

                    def changing(path, names, fault=fault, originals=originals):
                        nonlocal calls
                        if names == read._PLACE_COLUMNS:
                            calls += 1
                            if calls == 2:
                                originals[path] = path.read_bytes()
                                write_places(
                                    path,
                                    [
                                        place_row(
                                            place_id=""
                                            if fault == "decode"
                                            else "SYN-A"
                                        )
                                    ],
                                    schema_version="syn-wrong"
                                    if fault == "schema"
                                    else "2.0.0",
                                )
                        yield from source(path, names)

                    before = self.bytes()
                    try:
                        with patch.object(read, "_source_rows", changing):
                            self.assertEqual(
                                self.run_tool(*argv),
                                (2, "REFUSED changed_between_passes\n"),
                            )
                        self.assertEqual(calls, 2)
                        self.assertEqual(self.bytes(), before)
                    finally:
                        for path, body in originals.items():
                            path.write_bytes(body)
