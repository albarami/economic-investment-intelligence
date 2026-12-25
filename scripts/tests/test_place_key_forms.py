"""The key rule of make_area, held against every form of key that the build makes.

One file of cases, ``web/tests/fixtures/place-keys.json``, is read here and by
``web/tests/unit/area-request.test.ts``: the server's rule and the page's rule
answer the same keys. This module also makes keys with the build's own
functions and reads the two reviewed files, so a form of key that the build
makes and the rule lacks fails here before it reaches a release.

Every boundary, name and landmark body below is invented.
"""

from __future__ import annotations

import importlib.util
import json
import re
import unittest
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import cast

from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import box

from eii_custodian.publicdata.frame.gazetteer import administrative_rows
from eii_custodian.publicdata.frame.geometry import Boundary
from eii_custodian.publicdata.gis.layers import _landmark_keys, _LandmarkBody
from eii_custodian.publicdata.places.review import (
    load_flagship_candidates,
    load_showcase_gazetteer,
)
from eii_product.tools.areas import INVALID_ARGUMENT
from eii_product.tools.make_area import ArgumentError, PinRequest, validate_request

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads(
    (ROOT / "web/tests/fixtures/place-keys.json").read_text(encoding="utf-8")
)
REVIEW = ROOT / "custodian/publicdata/review"
ACCEPTED = [key for group in CASES["accepted"] for key in group["keys"]]
REFUSED = [key for group in CASES["refused"] for key in group["keys"]]
PREFIXES = ("district", "zone", "municipality", "landmark", "building")
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"
FORBIDDEN_RUNS = (8, 11)


def answer(key: object) -> object:
    """The server's rule on one key. Every other part of the request is valid."""
    return validate_request({"place_key": key, "mode": "distance", "cutoff": 250}, None)


def group(form: str) -> tuple[re.Pattern[str], list[str]]:
    """The pattern of one form and its accepted cases."""
    (found,) = [item for item in CASES["accepted"] if item["form"] == form]
    return re.compile(str(found["pattern"])), [str(key) for key in found["keys"]]


def expected(key: str) -> bool:
    """The rule in plain steps, written without the rule's own expression.

    Plain letters, digits, ``_`` and ``-`` only; at most one colon, and before
    it one of the five prefixes; a letter first without a prefix, a letter or
    a digit first after one; no run of exactly eight or eleven digits.
    """
    head, colon, tail = key.partition(":")
    if colon and head not in PREFIXES:
        return False
    body = tail if colon else head
    if not body or any(char not in LETTERS + DIGITS + "_-" for char in body):
        return False
    if body[0] not in (LETTERS + DIGITS if colon else LETTERS):
        return False
    run = 0
    for char in key + ":":
        if char in DIGITS:
            run += 1
            continue
        if run in FORBIDDEN_RUNS:
            return False
        run = 0
    return True


KEY_PARTS = st.one_of(
    st.sampled_from((*PREFIXES, "activity", "register", "lm", "INVENTED")),
    st.sampled_from((":", "-", "_", "/", ".", " ", "\n", "\u0660", "\u00e9")),
    st.integers(min_value=1, max_value=13).map(lambda length: "7" * length),
    st.text(alphabet="azAZ09_-:", max_size=4),
)


def require_withdrawn_members(
    rows: Sequence[Mapping[str, object]], withdrawn: Mapping[str, str]
) -> None:
    """The temporary entry expires when the reviewed membership is repaired."""
    by_key = {row["place_key"]: row for row in rows}
    for key, district in withdrawn.items():
        assert key in by_key, "withdrawn key must remain in reviewed rows"
        members = cast(list[str], by_key[key]["members"])
        assert district.removeprefix("district:") in members, (
            "replacement must be a reviewed member"
        )
        assert "QAT003096699" in members, (
            "reviewed row repaired: remove the withdrawn entry"
        )


class PlaceKeyForms(unittest.TestCase):
    """Both answers of the rule, and the three origins of a key."""

    def assert_accepted(self, key: str) -> None:
        try:
            parsed = answer(key)
        except ArgumentError:
            self.fail(f"the rule refuses {key!r}")
        self.assertIsInstance(parsed, PinRequest)
        assert isinstance(parsed, PinRequest)
        self.assertEqual(parsed.place_key, key, "no key is rewritten")
        self.assertIsNone(parsed.latitude, "no coordinate is guessed")
        self.assertIsNone(parsed.longitude, "no coordinate is guessed")

    def assert_refused(self, key: object) -> None:
        with self.assertRaises(ArgumentError, msg=f"accepted: {key!r}") as refusal:
            answer(key)
        self.assertEqual(str(refusal.exception), INVALID_ARGUMENT)

    def assert_stands(self, key: str, form: str) -> None:
        """A made key stands in the file of cases by the pattern of its form."""
        pattern, keys = group(form)
        self.assertIsNotNone(pattern.fullmatch(key), f"{key} is not of form {form}")
        self.assertTrue(keys, f"no case of form {form}")

    def test_the_cases_hold_both_answers_and_no_key_twice(self) -> None:
        self.assertTrue(ACCEPTED)
        self.assertTrue(REFUSED)
        self.assertEqual(len(set(ACCEPTED + REFUSED)), len(ACCEPTED) + len(REFUSED))

    def test_every_accepted_case_is_of_the_pattern_of_its_form(self) -> None:
        for cases in CASES["accepted"]:
            pattern = re.compile(cases["pattern"])
            for key in cases["keys"]:
                with self.subTest(form=cases["form"], key=key):
                    self.assertIsNotNone(pattern.fullmatch(key))

    def test_every_accepted_case_passes_the_rule_as_it_stands(self) -> None:
        for key in ACCEPTED:
            with self.subTest(key=key):
                self.assert_accepted(key)

    def test_every_refused_case_is_refused(self) -> None:
        for key in REFUSED:
            with self.subTest(key=key):
                self.assert_refused(key)

    def test_a_run_of_exactly_eight_or_eleven_digits_is_refused(self) -> None:
        heads = ("landmark:", "building:", "district:", "INVENTED_", "lm-")
        for length in FORBIDDEN_RUNS:
            for head in heads:
                with self.subTest(head=head, length=length):
                    self.assert_refused(head + "7" * length)
        for length in (7, 9, 10, 12):
            with self.subTest(length=length):
                self.assert_accepted("landmark:" + "7" * length)

    def test_the_reviewed_cases_are_exactly_the_keys_of_the_two_reviewed_files(
        self,
    ) -> None:
        reviewed = [
            str(row["place_key"])
            for loader, name in (
                (load_showcase_gazetteer, "showcase_gazetteer.yaml"),
                (load_flagship_candidates, "flagship_candidates.yaml"),
            )
            for row in loader(REVIEW / name, None)[1]
        ]
        self.assertTrue(reviewed)
        self.assertEqual(sorted(group("reviewed")[1]), sorted(reviewed))
        self.assertEqual(
            sorted(
                key
                for key in ACCEPTED
                if key.partition(":")[0] in {"landmark", "building"}
            ),
            sorted(reviewed),
            "a reviewed form of key stands in the cases only as a reviewed key",
        )
        for key in reviewed:
            with self.subTest(key=key):
                self.assert_accepted(key)

    def test_withdrawn_places_still_need_the_temporary_entry(self) -> None:
        self.assertIsNotNone(
            importlib.util.find_spec("eii_product.tools.withdrawn_places")
        )
        from eii_product.tools.withdrawn_places import WITHDRAWN_PLACES

        self.assertEqual(
            dict(WITHDRAWN_PLACES), {"landmark:0": "district:QAT001069812"}
        )
        with self.assertRaises(TypeError):
            WITHDRAWN_PLACES["landmark:0"] = "district:INVENTED"  # type: ignore[index]
        rows = load_showcase_gazetteer(REVIEW / "showcase_gazetteer.yaml", None)[1]
        require_withdrawn_members(rows, WITHDRAWN_PLACES)

    def test_withdrawn_tie_refuses_each_disagreement(self) -> None:
        key, district = "landmark:0", "district:QAT001069812"
        members = ["QAT001069812", "QAT003096699"]
        for rows, message in (
            ([], "withdrawn key must remain in reviewed rows"),
            (
                [{"place_key": key, "members": ["QAT003096699"]}],
                "replacement must be a reviewed member",
            ),
            (
                [{"place_key": key, "members": [members[0]]}],
                "reviewed row repaired: remove the withdrawn entry",
            ),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(AssertionError, message):
                    require_withdrawn_members(rows, {key: district})
        require_withdrawn_members(
            [{"place_key": key, "members": members}], {key: district}
        )

    def test_an_administrative_key_of_the_frame_passes_and_stands_in_the_cases(
        self,
    ) -> None:
        def boundary(key: str) -> Boundary:
            return Boundary(key, "INVENTED-Court", "ساحة مخترعة", "7", box(0, 0, 1, 1))

        rows = administrative_rows(
            [boundary("7")],
            [boundary("INVENTED_zone")],
            [boundary("INVENTED-null")],
            [],
        )
        self.assertEqual(
            [row["place_key"] for row in rows],
            ["municipality:7", "zone:INVENTED_zone", "district:INVENTED-null"],
        )
        for row in rows:
            with self.subTest(key=row["place_key"]):
                self.assert_accepted(row["place_key"])
                self.assert_stands(row["place_key"], "administrative")
                self.assertIn(row["place_key"], ACCEPTED)

    def test_a_landmark_key_and_its_tie_pass_and_stand_in_the_cases(self) -> None:
        body = _LandmarkBody(
            "INVENTED-Garden", "حديقة مخترعة", Decimal("1.0"), Decimal("1.0")
        )
        (first, _), (second, _) = _landmark_keys([body, body])
        self.assertEqual(second, first + "_2", "the second equal body gains _2")
        self.assert_accepted(first)
        self.assert_stands(first, "landmark")
        self.assert_accepted(second)
        self.assert_stands(second, "landmark_tie")

    @settings(database=None, max_examples=400)
    @given(st.lists(KEY_PARTS, max_size=5).map("".join))
    def test_the_rule_answers_any_text_as_its_plain_steps_do(self, key: str) -> None:
        if expected(key):
            self.assert_accepted(key)
        else:
            self.assert_refused(key)

    def test_the_plain_steps_answer_the_cases_as_the_file_says(self) -> None:
        for key in ACCEPTED:
            with self.subTest(key=key):
                self.assertTrue(expected(key))
        for key in REFUSED:
            with self.subTest(key=key):
                self.assertFalse(expected(key))

    def test_a_key_that_is_no_text_is_refused(self) -> None:
        for key in (None, 7, 7.5, True, ["landmark:0"], {"key": "landmark:0"}):
            with self.subTest(key=key):
                self.assert_refused(key)


if __name__ == "__main__":
    unittest.main()
