"""Record 0315: four boxes of slice four are split, and no clause is lost.

Each clause of the four boxes stands word for word in one task. The sum of each
whole box as it stood before the split shows that this list holds all of it.
"""

import hashlib
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / "TASKS.md"
LINK = "[decision 0315](docs/decisions/0315-four-boxes-of-slice-four-are-split.md)"
# A moved box may be ticked only when it stands here with the test file that
# proves it; the entry and the tick come in the same change.
PROVED: dict[str, str] = {}
# The box, the sum of its old words, then each clause and its one home.
BOXES = (
    (
        "S4-T04 box 7",
        "56b7e2d7b09c75a89b78a4b1e9a5695cf2411da1147dfc99445382f37299cbba",
        (
            (
                "S4-T04",
                "the movement generator emits the three one-way splits "
                "`age_band`, `gender` and `nationality_group` of each "
                "presence and flow cell as split counts and `panel_devices` "
                "only, with no cross and no person-level row (SYN-89, "
                "DAT-169)",
            ),
            (
                "S5-T09",
                "shares are computed only from published, treated and "
                "rounded split values over their own published total after "
                "PRV-134 pooling and suppression, never stored in a feed and "
                "never computed from unreleased counts",
            ),
            (
                "S5-T09",
                "planted stored shares and shares computed from unreleased "
                "counts fail (TST-260)",
            ),
            (
                "S4-T04",
                "each row of a split feed table carries `panel_devices`, as "
                "its parent table does",
            ),
            (
                "S4-T04",
                "a planted gender attribute on a worker, residence or "
                "company record fails while the movement splits pass "
                "(TST-262)",
            ),
            (
                "S4-T04",
                "the presence tables follow the omission and kept-cell rule "
                "of SYN-57: a planted row of `presence_split_hourly` for a "
                "group with a segment row omitted from `presence_hourly` "
                "fails, and a planted premature omission of a split value "
                "under the minimum panel devices of the active parameter set "
                "(20 under set A, 30 under set B) of a kept presence cell "
                "fails (DAT-169, TST-260)",
            ),
        ),
    ),
    (
        "S4-T08 box 3",
        "d335764bec866943e8f0969aef956d83fe749a1e298b85151d0a87162a5c6a95",
        (
            (
                "S4-T08",
                "each row of the count tables `presence_hourly` and "
                "`od_hourly` carries its panel devices, and rows of those "
                "two tables under the minimum panel devices of the active "
                "parameter set, 20 under set A and 30 under set B, are "
                "omitted before conformance, with their withheld coverage "
                "recorded in the feed's coverage note",
            ),
            (
                "S4-T08",
                "the split feed tables `presence_split_hourly` and "
                "`od_split_hourly` hold rows only for cells that their count "
                "table keeps, and within a kept cell every split value is "
                "written with its count and `panel_devices`, the values "
                "below the minimum included",
            ),
            (
                "S5-T09",
                "a split feed row never leaves the custodian plane",
            ),
            (
                "S5-T09",
                "the release build pools and suppresses under PRV-134, and "
                "no released value is below its family's minimum",
            ),
            (
                "S4-T08",
                "a planted premature omission of a split value under the "
                "minimum panel devices of the active parameter set (20 under "
                "set A, 30 under set B) of a kept cell fails, and a planted "
                "split row for a cell that its count table omitted fails "
                "(TST-260, SYN-57)",
            ),
        ),
    ),
    (
        "S4-T08 box 7",
        "e8ed60eb7fa483dfe72414d32c62c4d18f2293f2c74a745a4ad386888ef3eab2",
        (
            (
                "S4-T08",
                "the flow generator emits the same three one-way splits as "
                "presence, of person trips before any conversion to "
                "vehicles, as split counts and `panel_devices` only, with no "
                "cross and no person-level row (SYN-89, DAT-169)",
            ),
            (
                "S5-T09",
                "shares are computed only from published, treated and "
                "rounded split values over their own published total after "
                "PRV-134 pooling and suppression, never stored in a feed and "
                "never computed from unreleased counts",
            ),
            (
                "S5-T09",
                "planted stored shares and shares computed from unreleased "
                "counts fail (TST-260)",
            ),
        ),
    ),
    (
        "S4-T20 box 1",
        "0823e738d2e1b525fc4bde290a79df3dc51b6b84f372cbcb13c8f4e9ef13b44e",
        (
            (
                "S4-T20",
                "each signed batch of the activity spine also gives a "
                "reviewed English name for each code, with its source and "
                "its reader",
            ),
            (
                "S4-T20",
                "the codes of food service and of the playbooks come first",
            ),
            (
                "S6-T38",
                "an activity can be found by its English name and by a part "
                "of either name, and a code without a reviewed name shows "
                "its Arabic name alone",
            ),
        ),
    ),
)


def sections(text: str) -> dict[str, str]:
    """The words of each task, by its identifier."""
    found: dict[str, str] = {}
    for part in re.split(r"(?m)^### ", text)[1:]:
        found[part.split(" ", 1)[0]] = part
    return found


def moved_line(box: str, words: str, mark: str = " ") -> str:
    """The one line that holds the moved words of a box in their new task."""
    return f"- Amendment ({LINK}, from {box}, word for word): [{mark}] {words}."


def split_faults(text: str) -> list[str]:
    """One line for each clause that is lost, doubled, changed or ticked early."""
    tasks = sections(text)
    listed = Counter(words for _, _, clauses in BOXES for _, words in clauses)
    faults = [
        f"stands {text.count(words)} times and not {times}: {words}"
        for words, times in listed.items()
        if text.count(words) != times
    ]
    for box, _, clauses in BOXES:
        task = box.split(" ", 1)[0]
        kept = "; ".join(words for home, words in clauses if home == task)
        moved = "; ".join(words for home, words in clauses if home != task)
        for home, words in clauses:
            place = tasks.get(home, "")
            if home != task:
                # Two boxes send the same words, so each line names its origin.
                place = "\n".join(x for x in place.splitlines() if f"from {box}," in x)
            if words not in place:
                faults.append(f"{box}: {home} lacks: {words}")
        here = tasks.get(task, "")
        if here.count(f"[ ] {kept}") + here.count(f"[x] {kept}") != 1:
            faults.append(f"{box}: {task} has no single box: {kept}")
        goal = next(home for home, _ in clauses if home != task)
        lines = tasks.get(goal, "").splitlines()
        if box not in PROVED and moved_line(box, moved, "x") in lines:
            faults.append(f"{box}: {goal} is ticked without a named proof: {moved}")
        elif lines.count(moved_line(box, moved, "x" if box in PROVED else " ")) != 1:
            faults.append(f"{box}: {goal} has no single open box: {moved}")
    return faults


class FourBoxesSplitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = TASKS.read_text(encoding="utf-8")

    def moved(self) -> list[tuple[str, str, str]]:
        """Each box with the task and the exact line that holds its moved words."""
        found = []
        for box, _, clauses in BOXES:
            away = [(h, words) for h, words in clauses if not box.startswith(h)]
            line = moved_line(box, "; ".join(words for _, words in away))
            found.append((box, away[0][0], line))
        return found

    def test_the_list_holds_the_whole_of_each_old_box(self) -> None:
        for box, digest, clauses in BOXES:
            old = "; ".join(words for _, words in clauses)
            with self.subTest(box=box):
                self.assertEqual(hashlib.sha256(old.encode()).hexdigest(), digest)

    def test_every_clause_stands_in_its_one_home(self) -> None:
        self.assertEqual(split_faults(self.text), [])

    def test_a_named_proof_is_a_file(self) -> None:
        for box, proof in PROVED.items():
            with self.subTest(box=box):
                self.assertTrue((ROOT / proof).is_file())

    def test_a_clause_left_out_is_named(self) -> None:
        for box, _, clauses in BOXES:
            for home, words in clauses:
                with self.subTest(box=box, words=words[:60]):
                    faults = split_faults(self.text.replace(words, ""))
                    self.assertIn(f"{box}: {home} lacks: {words}", faults)

    def test_a_tick_without_a_named_proof_is_named(self) -> None:
        for box, home, line in self.moved():
            with self.subTest(box=box):
                self.assertEqual(self.text.count(line), 1)
                early = self.text.replace(line, line.replace("[ ]", "[x]"))
                named = [x for x in split_faults(early) if "without a named" in x]
                self.assertEqual(len(named), 1)
                self.assertTrue(named[0].startswith(f"{box}: {home} is ticked"))

    def test_a_line_without_its_checkbox_is_named(self) -> None:
        for box, home, line in self.moved():
            with self.subTest(box=box):
                bare = self.text.replace(line, line.replace("[ ] ", ""))
                faults = split_faults(bare)
                self.assertEqual(len(faults), 1)
                self.assertTrue(
                    faults[0].startswith(f"{box}: {home} has no single open box")
                )

    def test_the_same_line_twice_is_named(self) -> None:
        for box, home, line in self.moved():
            with self.subTest(box=box):
                twice = self.text.replace(line, f"{line}\n{line}")
                named = [x for x in split_faults(twice) if x.startswith(box)]
                self.assertEqual(len(named), 1)
                self.assertIn(f"{home} has no single open box", named[0])

    def test_a_copy_in_another_task_is_named(self) -> None:
        for box, _, line in self.moved():
            with self.subTest(box=box):
                self.assertEqual(self.text.count("### S4-T09 "), 1)
                copied = self.text.replace("### S4-T09 ", f"{line}\n### S4-T09 ")
                self.assertTrue(
                    any(x.startswith("stands") for x in split_faults(copied))
                )


if __name__ == "__main__":
    unittest.main()
