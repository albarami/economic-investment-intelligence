"""The place where the check of a feed works: told by the caller, apart from the feed."""

import inspect
import os
import stat
from collections.abc import Callable
from pathlib import Path

import pytest
from custodian.tests.worldgen import (
    month_support,
    test_month_feed,
    test_residence_feed,
    test_wage_feed,
)
from custodian.tests.worldgen.month_support import SEED, month_args
from custodian.tests.worldgen.test_invented_run import again, inputs_of, nothing_left
from custodian.tests.worldgen.test_run_steps import steps_of

from eii_custodian.release.work_folder import WorkFolderRefusal
from eii_custodian.worldgen import invented_run, run_steps
from eii_custodian.worldgen.employment.feed import write_employment_feed
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.months import write_register_window
from eii_custodian.worldgen.register.snapshot import write_december_month
from eii_custodian.worldgen.residence.feed import write_residence_feed
from eii_custodian.worldgen.wages.feed import write_wage_feed


def _jobs(root: Path):
    return test_month_feed.write(test_month_feed.walk_for(60), root)


def _homes(root: Path):
    return test_residence_feed.publish(root, *test_residence_feed.stayers(60))


def _pay(root: Path):
    return test_wage_feed.write(root)


def _month(root: Path):
    return write_december_month(*month_args(root), seed=SEED, interim=True)


def _window(root: Path):
    return write_register_window(*month_args(root), seed=SEED, interim=True)


# Each writer on its small invented world, the module that gives it its place, its
# scratch folder and the folder that it publishes.
WRITERS = {
    "employment": (_jobs, test_month_feed, "scratch", "feed"),
    "residence": (_homes, test_residence_feed, "homes-scratch", "homes"),
    "wages": (_pay, test_wage_feed, "scratch", "feed"),
    "register month": (_month, month_support, "scratch", "month"),
    "register window": (_window, month_support, "scratch", "month"),
}


@pytest.fixture(params=WRITERS)
def writer(request):
    return WRITERS[request.param]


def _bytes(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_each_writer_works_in_the_told_place_and_leaves_it_empty(
    writer, tmp_path, monkeypatch
):
    write, module, _scratch, feed = writer
    place = tmp_path / "told"
    place.mkdir()
    seen = []
    real = os.mkdir

    def watching(name, mode=0o777, *, dir_fd=None):
        if dir_fd is not None:
            held = os.fstat(dir_fd)
            if (held.st_dev, held.st_ino) == (place.stat().st_dev, place.stat().st_ino):
                seen.append(mode)
        return real(name, mode, dir_fd=dir_fd)

    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.setattr(module, "work_place", lambda _root: place)
    monkeypatch.setattr(os, "mkdir", watching)
    assert write(first).report.verdict == "pass"
    assert seen == [stat.S_IRWXU]
    assert list(place.iterdir()) == []
    assert write(second).report.verdict == "pass"
    assert _bytes(first / feed) == _bytes(second / feed)


def _missing(root: Path, _scratch: Path) -> Path:
    return root / "nowhere"


def _equal(_root: Path, scratch: Path) -> Path:
    return scratch


def _inside(_root: Path, scratch: Path) -> Path:
    return scratch / "inside"


def _above(root: Path, _scratch: Path) -> Path:
    return root


def _linked(target: Callable[[Path, Path], Path]) -> Callable[[Path, Path], Path]:
    def link(root: Path, scratch: Path) -> Path:
        pointer = root.parent / "pointer"
        pointer.symlink_to(target(root, scratch), target_is_directory=True)
        return pointer

    return link


PLACES = {
    "missing": (_missing, "WORK_PLACE"),
    "the feed itself": (_equal, "WORK_INSIDE_INPUT"),
    "in the feed": (_inside, "WORK_PLACE"),
    "above the feed": (_above, "WORK_INSIDE_INPUT"),
    "a link to the feed": (_linked(_equal), "WORK_PLACE"),
    "a link above the feed": (_linked(_above), "WORK_PLACE"),
}


@pytest.mark.parametrize("place", PLACES)
def test_a_wrong_place_refuses_and_nothing_is_published(
    writer, tmp_path, monkeypatch, place
):
    write, module, scratch, feed = writer
    choose, word = PLACES[place]
    root = tmp_path / "world"
    root.mkdir()
    told = choose(root, root / scratch)
    monkeypatch.setattr(module, "work_place", lambda _root: told)
    made = []
    real = os.mkdir

    def watching(name, mode=0o777, *, dir_fd=None):
        if dir_fd is not None:  # only the folder of the check is made in a held one
            made.append(name)
        return real(name, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "mkdir", watching)
    with pytest.raises(WorkFolderRefusal, match=rf"^{word}$"):
        write(root)
    assert not (root / feed).exists()
    assert made == []


@pytest.mark.parametrize(
    "function",
    [
        write_employment_feed,
        write_residence_feed,
        write_wage_feed,
        write_december_month,
        write_register_window,
    ],
)
def test_no_writer_has_a_place_of_its_own(function):
    told = inspect.signature(function).parameters["work_parent"]
    assert told.default is inspect.Parameter.empty


@pytest.fixture(scope="module")
def ready(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield inputs_of(tmp_path_factory.mktemp("places"), patch)


def _watch_the_checks(monkeypatch, then=lambda _place: None) -> list[Path]:
    """Each place that the run hands to a writer, in order."""
    seen: list[Path] = []
    for name in ("write_register_window", "write_residence_feed"):
        real = getattr(run_steps, name)

        def watched(*args, _real=real, **kwargs):
            seen.append(kwargs.get("work_parent") or args[-1])
            then(seen[-1])
            return _real(*args, **kwargs)

        monkeypatch.setattr(run_steps, name, watched)
    for name in ("produce_months", "produce_wage_months"):
        real = getattr(run_steps, name)

        def handed(inputs, _real=real):
            seen.append(inputs.work_parent)
            then(seen[-1])
            return _real(inputs)

        monkeypatch.setattr(run_steps, name, handed)
    return seen


def test_a_run_hands_one_private_empty_place_to_all_four(ready, tmp_path, monkeypatch):
    root = tmp_path / "steps"

    def private(place: Path) -> None:
        info = place.lstat()
        assert stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
        assert list(place.iterdir()) == []

    seen = _watch_the_checks(monkeypatch, private)
    run_steps.run_steps(steps_of(ready), root)
    assert seen == [root / run_steps.STEP_WORK] * 4
    assert not (root / run_steps.STEP_WORK).exists()


@pytest.mark.parametrize("error", [RuntimeError("SYN stop"), KeyboardInterrupt()])
def test_a_stopped_run_keeps_its_first_failure_and_clears_the_place(
    ready, tmp_path, monkeypatch, error
):
    def stopped(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(run_steps, "link", stopped)
    root = tmp_path / "steps"
    with pytest.raises(type(error)) as caught:
        run_steps.run_steps(steps_of(ready), root)
    assert caught.value is error
    assert not (root / run_steps.STEP_WORK).exists()
    inputs = again(ready, tmp_path / "caller")
    with pytest.raises(type(error)):
        invented_run.run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize("found", ["left", "replaced"])
def test_what_somebody_put_there_stays_and_the_run_refuses(
    ready, tmp_path, monkeypatch, found
):
    root = tmp_path / "steps"
    place = root / run_steps.STEP_WORK
    real = run_steps.link

    def planting(*args, **kwargs):
        told = real(*args, **kwargs)
        if found == "left":
            (place / "foreign").write_bytes(b"INVENTED")
        else:
            place.rename(root / "moved")
            place.mkdir()
        return told

    monkeypatch.setattr(run_steps, "link", planting)
    with pytest.raises(WorldRefusal, match=r"^run_step_refused:step_work$"):
        run_steps.run_steps(steps_of(ready), root)
    assert place.is_dir()
    if found == "left":
        assert (place / "foreign").read_bytes() == b"INVENTED"


def test_a_taken_place_refuses_before_any_step(ready, tmp_path, monkeypatch):
    root = tmp_path / "steps"
    (root / run_steps.STEP_WORK).mkdir(parents=True)
    seen = _watch_the_checks(monkeypatch)
    with pytest.raises(FileExistsError):
        run_steps.run_steps(steps_of(ready), root)
    assert seen == []
