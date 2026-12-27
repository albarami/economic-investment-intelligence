"""Bounded, locked admission with no fixation, eviction or shared state.

A session without a request for two hours ends (decision 0273): the cases
below move a clock of their own and never wait by a real one.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Thread

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_core.shapes import canonical_ring, ring_sha256
from eii_product.api import session_store
from eii_product.api.release import MountedRelease
from eii_product.api.session_store import CapReached, SessionKey, SessionStore
from eii_product.config import ConfigError
from eii_product.tools.make_area import ShapeMiss

# Decision 0273 item 1, in seconds: written from the record, not read from the code.
TWO_HOURS = 2 * 60 * 60
HALF_A_SECOND = 0.5


class Clock:
    """A clock that only goes forward, and only when the test moves it."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def move(self, seconds: float) -> None:
        assert seconds >= 0
        self.now += seconds


class Held:
    """What a mounted release keeps for each session, forgotten by its own call."""

    def __init__(self) -> None:
        self.answered: dict[str, dict[str, str]] = {}
        self.kept: dict[str, dict[str, str]] = {}

    forget_session = getattr(MountedRelease, "forget_session", lambda *_: None)


def timed(cap: int, clock: Clock, forget=None) -> SessionStore:
    """A store on the test's clock. The code before decision 0273 took neither
    argument and ended nothing: there each case fails at its own assertion."""
    try:
        return SessionStore(cap, clock=clock, forget=forget)
    except TypeError:
        return SessionStore(cap)


def ring(number: int = 1):
    return canonical_ring(
        ((number, 1), (number, 2), (number + 1, 2), (number, 1)),
    )


def visitor(store: SessionStore, held: Held, number: int) -> SessionKey:
    """One admitted visitor with an area, a Fact and a chain of its own."""
    found = store.admit(None)
    assert isinstance(found, SessionKey) and found.created
    found.shapes.add(ring(number))
    held.answered[found.key] = {f"INVENTED-fact-{number}": "INVENTED"}
    held.kept[found.key] = {f"INVENTED-chain-{number}": "INVENTED"}
    return found


def holds_all(store: SessionStore, held: Held, found: SessionKey, number: int) -> bool:
    """Its area, its Fact and its chain are all still there (the look renews)."""
    area = store.shapes(found.key).find(ring_id(number))
    return (
        not isinstance(area, ShapeMiss)
        and area.ring == ring(number)
        and held.answered.get(found.key) == {f"INVENTED-fact-{number}": "INVENTED"}
        and held.kept.get(found.key) == {f"INVENTED-chain-{number}": "INVENTED"}
    )


def holds_nothing(store: SessionStore, held: Held, found: SessionKey) -> bool:
    """The store, the Facts and the chains have all lost the key itself."""
    return (
        store.shapes(found.key).seat is None
        and len(store.shapes(found.key)) == 0
        and found.key not in held.answered
        and found.key not in held.kept
    )


def ring_id(number: int) -> str:
    return ring_sha256(ring(number))


def look(store: SessionStore, key: str, how: str):
    """One look of a request; the session's own shapes, or None when not live."""
    if how == "admit":
        found = store.admit(key)
        return None if isinstance(found, CapReached) or found.created else found.shapes
    shapes = store.shapes(key, key) if how == "seat" else store.shapes(key)
    return shapes if shapes.seat == key else None


LOOKS = ("admit", "shapes", "seat")


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, "3", None])
def test_bad_cap(cap):
    with pytest.raises(ConfigError):
        SessionStore(cap)


def test_admission_cap_no_fixation_no_eviction_restart():
    store = SessionStore(3)
    held = [store.admit("INVENTED-client") for _ in range(3)]
    assert len({s.key for s in held}) == 3
    assert all(s.key != "INVENTED-client" and len(s.key) >= 43 for s in held)
    ring = canonical_ring(((1, 1), (1, 2), (2, 2), (1, 1)))
    identity = held[0].shapes.add(ring)
    assert isinstance(store.admit(None), CapReached)
    assert isinstance(store.admit("INVENTED-unknown"), CapReached)
    assert store.count == 3
    assert store.admit(held[0].key).shapes.find(identity).ring == ring
    assert isinstance(held[1].shapes.find(identity), ShapeMiss)
    assert isinstance(SessionStore(3).shapes(held[0].key).find(identity), ShapeMiss)
    assert isinstance(store.shapes(None).find(identity), ShapeMiss)
    assert store.count == 3


def test_race_for_last_slot():
    store = SessionStore(3)
    store.admit(None)
    store.admit(None)
    barrier = Barrier(2)

    def admit(_):
        barrier.wait()
        return store.admit(None)

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(admit, range(2)))
    assert sum(isinstance(item, CapReached) for item in result) == 1
    assert store.count == 3


def test_release_frees_only_a_new_allocation():
    store = SessionStore(2)
    kept = store.admit(None)
    again = store.admit(kept.key)
    assert again.created is False
    store.release(again)
    assert store.count == 1
    assert store.admit(kept.key).created is False
    fresh = store.admit(None)
    assert isinstance(store.admit(None), CapReached)
    store.release(fresh)
    assert store.count == 1
    assert store.shapes(fresh.key).seat is None
    store.release(fresh)
    assert store.count == 1
    assert not isinstance(store.admit(None), CapReached)


def test_release_of_a_foreign_store_key_removes_nothing():
    store, other = SessionStore(2), SessionStore(2)
    kept = store.admit(None)
    stranger = other.admit(None)
    store.release(SessionKey(kept.key, stranger.shapes, True))
    assert store.count == 1
    assert store.admit(kept.key).created is False


def race_for_last_slot_with_a_failed_commit(fail_first: bool) -> None:
    # Two requests at the cap minus one; the one whose commit fails releases.
    store = SessionStore(3)
    store.admit(None)
    store.admit(None)
    barrier, finished = Barrier(2), Event()
    seen: list[int] = []

    def failing(_):
        barrier.wait()
        try:
            found = store.admit(None)
            seen.append(store.count)
            if not isinstance(found, CapReached):
                store.release(found)
            return found
        finally:
            finished.set()

    def succeeding(_):
        barrier.wait()
        found = store.admit(None)
        seen.append(store.count)
        if isinstance(found, CapReached):  # a 429, retried by its client
            assert finished.wait(5)
            found = store.admit(None)
            seen.append(store.count)
        return found

    with ThreadPoolExecutor(2) as pool:
        if fail_first:
            lost, won = pool.submit(failing, 0), pool.submit(succeeding, 0)
        else:
            won, lost = pool.submit(succeeding, 0), pool.submit(failing, 0)
        assert not isinstance(won.result(), CapReached) and won.result().created
        lost.result()
    assert max(seen) <= 3
    assert store.count == 3
    assert store.admit(won.result().key).created is False


def test_concurrent_last_slot_with_a_failed_commit():
    for turn in range(200):
        race_for_last_slot_with_a_failed_commit(turn % 2 == 0)


def test_store_held_back_from_a_paused_failure_admits_after_release():
    store = SessionStore(3)
    store.admit(None)
    store.admit(None)
    holding, released = Event(), Event()

    def failing():
        found = store.admit(None)
        holding.set()
        released.wait()
        store.release(found)

    worker = Thread(target=failing)
    worker.start()
    holding.wait()
    assert isinstance(store.admit(None), CapReached)
    assert store.count == 3
    released.set()
    worker.join()
    assert store.count == 2
    assert store.admit(None).created is True
    assert store.count == 3


# Each wait of the model, in seconds: around the hour and around the two hours.
WAITS = (1, 3599, 3600, 3601, TWO_HOURS - 1, TWO_HOURS, TWO_HOURS + 1)


@settings(max_examples=200, deadline=None)
@given(
    steps=st.lists(
        st.tuples(
            st.sampled_from(["new", "old", "release", "look", "wait"]),
            st.integers(0, 7),
        )
    ),
    cap=st.integers(1, 4),
)
def test_admit_and_release_match_a_model(steps, cap):
    """The model is decision 0273: a session is live while its last request is
    less than two hours old (item 1); an admission and a look with its key are
    requests (item 2); the end is carried out at the next admission, and at
    the next look at that session (item 4); a full list of live sessions
    refuses (item 5); an ended key is an unknown key (item 6)."""
    clock = Clock()
    forgotten: list[str] = []
    store = timed(cap, clock, forgotten.append)
    handed: list[SessionKey] = []
    live: dict[str, float] = {}  # each listed session and its last request
    ended: list[str] = []

    def end(key: str) -> None:
        del live[key]
        ended.append(key)

    def admission() -> None:
        for key in [k for k, last in live.items() if clock.now - last >= TWO_HOURS]:
            end(key)

    for action, index in steps:
        if action == "wait":
            clock.move(WAITS[index % len(WAITS)])
        elif action == "new":
            admission()
            found = store.admit(None)
            assert isinstance(found, CapReached) == (len(live) >= cap)
            if not isinstance(found, CapReached):
                assert found.created and found.key not in live
                assert found.key not in {held.key for held in handed}
                live[found.key] = clock.now
                handed.append(found)
        elif handed:
            chosen = handed[index % len(handed)]
            if action == "old":
                admission()
                found = store.admit(chosen.key)
                if chosen.key in live:
                    assert found.created is False and found.shapes is chosen.shapes
                    live[chosen.key] = clock.now
                else:
                    assert isinstance(found, CapReached) == (len(live) >= cap)
                    if not isinstance(found, CapReached):
                        assert found.created and found.key != chosen.key
                        assert found.key not in {held.key for held in handed}
                        live[found.key] = clock.now
                        handed.append(found)
            elif action == "look":
                if chosen.key in live and clock.now - live[chosen.key] >= TWO_HOURS:
                    end(chosen.key)
                found = store.shapes(chosen.key)
                if chosen.key in live:
                    assert found is chosen.shapes
                    live[chosen.key] = clock.now
                else:
                    assert found.seat is None and found is not chosen.shapes
            else:
                store.release(chosen)
                if chosen.created:
                    live.pop(chosen.key, None)
        assert store.count == len(live) <= cap
        assert sorted(forgotten) == sorted(ended)


def test_the_time_is_one_named_value_of_two_hours_beside_the_cap():
    assert getattr(session_store, "SESSION_IDLE_SECONDS", None) == TWO_HOURS
    assert session_store.SESSION_CAP == 1_000


@pytest.mark.parametrize("how", LOOKS)
def test_a_session_is_live_just_before_two_hours_and_ended_at_two_hours(how):
    clock, held = Clock(), Held()
    store = timed(3, clock, held.forget_session)
    early, late = visitor(store, held, 1), visitor(store, held, 2)
    clock.move(TWO_HOURS - HALF_A_SECOND)
    assert look(store, early.key, how) is early.shapes
    assert holds_all(store, held, early, 1)
    clock.move(HALF_A_SECOND)
    # The other one had no request for exactly two hours: it has ended.
    assert look(store, late.key, how) is None
    assert holds_nothing(store, held, late)
    assert holds_all(store, held, early, 1)


@pytest.mark.parametrize("how", LOOKS)
def test_each_renewing_look_starts_the_time_again(how):
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    found = visitor(store, held, 1)
    for _ in range(3):
        clock.move(TWO_HOURS - HALF_A_SECOND)
        assert look(store, found.key, how) is found.shapes
    assert holds_all(store, held, found, 1)
    clock.move(TWO_HOURS)
    assert look(store, found.key, how) is None
    assert holds_nothing(store, held, found)


@pytest.mark.parametrize(
    "idle_look",
    [
        lambda store, key: store.shapes(key, "INVENTED-foreign-seat"),
        lambda store, key: store.shapes("INVENTED-unknown-key"),
        lambda store, key: store.shapes("INVENTED-unknown-key", key),
        lambda store, key: store.shapes(None),
        lambda store, key: store.shapes(None, key),
    ],
    ids=[
        "foreign-seat",
        "unknown-key",
        "unknown-key-own-seat",
        "no-key",
        "no-key-seat",
    ],
)
def test_a_look_that_is_not_the_sessions_own_renews_nothing(idle_look):
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    found = visitor(store, held, 1)
    clock.move(TWO_HOURS - HALF_A_SECOND)
    assert idle_look(store, found.key).seat is None
    assert store.count == 1
    clock.move(HALF_A_SECOND)
    assert look(store, found.key, "seat") is None
    assert holds_nothing(store, held, found)


def test_an_unknown_key_and_a_refused_look_renew_nothing():
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    first, second = visitor(store, held, 1), visitor(store, held, 2)
    clock.move(TWO_HOURS - HALF_A_SECOND)
    assert isinstance(store.admit(None), CapReached)
    assert isinstance(store.admit("INVENTED-unknown-key"), CapReached)
    assert store.count == 2
    clock.move(HALF_A_SECOND)
    fresh = store.admit("INVENTED-unknown-key")
    assert isinstance(fresh, SessionKey) and fresh.created
    assert store.count == 1
    assert holds_nothing(store, held, first) and holds_nothing(store, held, second)


@pytest.mark.parametrize("how", LOOKS)
def test_an_ended_key_renews_nothing_and_is_never_taken_up_again(how):
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    found = visitor(store, held, 1)
    clock.move(TWO_HOURS)
    assert look(store, found.key, how) is None
    assert holds_nothing(store, held, found)
    again = store.admit(found.key)
    assert isinstance(again, SessionKey) and again.created
    assert again.key != found.key and again.shapes is not found.shapes
    assert len(again.shapes) == 0 and again.key not in held.answered
    assert store.count == (2 if how == "admit" else 1)


def test_a_full_list_with_one_ended_session_admits_and_only_that_one_goes():
    clock, held = Clock(), Held()
    store = timed(3, clock, held.forget_session)
    left = visitor(store, held, 1)
    clock.move(1800)
    stayed = [visitor(store, held, 2), visitor(store, held, 3)]
    clock.move(TWO_HOURS - 1800)
    assert store.count == 3
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert store.count == 3
    assert holds_nothing(store, held, left)
    assert set(held.answered) == set(held.kept) == {found.key for found in stayed}
    assert holds_all(store, held, stayed[0], 2) and holds_all(store, held, stayed[1], 3)
    assert isinstance(store.admit(None), CapReached)


def test_a_full_list_of_live_sessions_refuses_and_every_one_keeps_all():
    clock, held = Clock(), Held()
    store = timed(3, clock, held.forget_session)
    found = []
    for number in (1, 2, 3):
        found.append(visitor(store, held, number))
        clock.move(600)
    # The oldest is one second short of two hours: every one is still live.
    clock.move(TWO_HOURS - 1800 - 1)
    for value in (None, "INVENTED-unknown-key"):
        assert isinstance(store.admit(value), CapReached)
    assert store.count == 3
    assert set(held.answered) == set(held.kept) == {one.key for one in found}
    for number, one in enumerate(found, 1):
        assert holds_all(store, held, one, number)


def test_many_more_visitors_than_places_are_all_admitted_one_after_the_other():
    clock, held = Clock(), Held()
    cap = 5
    store = timed(cap, clock, held.forget_session)
    for number in range(1, 61):
        found = store.admit(None)
        assert isinstance(found, SessionKey) and found.created, number
        found.shapes.add(ring(number))
        held.answered[found.key] = {f"INVENTED-fact-{number}": "INVENTED"}
        held.kept[found.key] = {f"INVENTED-chain-{number}": "INVENTED"}
        assert len(held.answered) <= store.count <= cap
        assert len(held.kept) <= store.count <= cap
        assert found.key in held.answered and found.key in held.kept
        # A fifth of two hours between two visitors: the sixth finds the first ended.
        clock.move(TWO_HOURS / cap)


def race_for_the_place_of_an_ended_session(turn: int) -> None:
    clock, held = Clock(), Held()
    forgotten: list[str] = []

    def forget(key: str) -> None:
        forgotten.append(key)
        held.forget_session(key)

    store = timed(3, clock, forget)
    left = visitor(store, held, 1)
    clock.move(1800)
    stayed = [visitor(store, held, 2), visitor(store, held, 3)]
    clock.move(TWO_HOURS - 1800)
    barrier = Barrier(2)
    seen: list[int] = []

    def admit(_):
        barrier.wait()
        found = store.admit(None)
        seen.append(store.count)
        return found

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(admit, range(2)))
    assert sum(isinstance(item, CapReached) for item in result) == 1, turn
    assert max(seen) <= 3 and store.count == 3
    assert forgotten == [left.key]
    assert holds_nothing(store, held, left)
    assert holds_all(store, held, stayed[0], 2) and holds_all(store, held, stayed[1], 3)


def test_two_new_visitors_race_for_the_one_place_an_ended_session_gives_back():
    for turn in range(200):
        race_for_the_place_of_an_ended_session(turn)


@pytest.mark.parametrize("how", LOOKS)
def test_an_old_visitor_who_comes_back_during_the_pass_is_ended_whole(how):
    # The pass of a new visitor is held inside the end of the old session
    # until the old visitor's own request has started: it gets nothing back.
    clock, held = Clock(), Held()
    reached, started = Event(), Event()
    forgotten: list[str] = []

    def forget(key: str) -> None:
        forgotten.append(key)
        reached.set()
        assert started.wait(30)
        held.forget_session(key)

    store = timed(2, clock, forget)
    old = visitor(store, held, 1)
    clock.move(1800)
    other = visitor(store, held, 2)
    clock.move(TWO_HOURS - 1800)
    result: dict[str, object] = {}

    def newcomer() -> None:
        try:
            result["new"] = store.admit(None)
        finally:
            reached.set()

    def returning() -> None:
        started.set()
        result["old"] = look(store, old.key, how)

    first, second = Thread(target=newcomer), Thread(target=returning)
    first.start()
    try:
        assert reached.wait(30)
        # The newcomer stands inside the pass, at the end of the old session.
        assert forgotten == [old.key]
        second.start()
        second.join()
    finally:
        started.set()
        first.join()
    assert isinstance(result["new"], SessionKey) and result["new"].created
    assert result["old"] is None
    assert forgotten == [old.key]
    assert store.count == 2
    assert holds_nothing(store, held, old)
    assert holds_all(store, held, other, 2)


def race_of_a_returning_visitor_with_the_pass(turn: int, how: str) -> None:
    # The clock reaches the two hours of the old session while it comes back.
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    old = visitor(store, held, 1)
    clock.move(TWO_HOURS - HALF_A_SECOND)
    barrier = Barrier(2)
    seen: list[int] = []

    def newcomer():
        barrier.wait()
        clock.move(HALF_A_SECOND)
        found = store.admit(None)
        seen.append(store.count)
        return found

    def returning():
        barrier.wait()
        found = look(store, old.key, how)
        seen.append(store.count)
        return found

    with ThreadPoolExecutor(2) as pool:
        if turn % 2:
            came, fresh = pool.submit(returning), pool.submit(newcomer)
        else:
            fresh, came = pool.submit(newcomer), pool.submit(returning)
        new, back = fresh.result(), came.result()
    assert isinstance(new, SessionKey) and new.created
    assert max(seen) <= 2 and store.count <= 2
    if back is old.shapes:
        # Renewed whole: its area, its Fact and its chain are all there.
        assert holds_all(store, held, old, 1)
        assert store.count == 2
    else:
        # Ended whole: the key is gone from the store, the Facts and the chains.
        assert back is None
        assert holds_nothing(store, held, old)


@pytest.mark.parametrize("how", LOOKS)
def test_a_visitor_who_comes_back_at_the_two_hours_is_renewed_or_ended_whole(how):
    for turn in range(200):
        race_of_a_returning_visitor_with_the_pass(turn, how)


def test_a_callback_that_raises_leaves_the_session_listed_ended_and_whole():
    clock, held = Clock(), Held()
    refusing = [True]
    asked: list[str] = []

    def forget(key: str) -> None:
        asked.append(key)
        if refusing[0]:
            raise RuntimeError("INVENTED-refusal")
        held.forget_session(key)

    store = timed(2, clock, forget)
    old = visitor(store, held, 1)
    clock.move(1800)
    other = visitor(store, held, 2)
    clock.move(TWO_HOURS - 1800)
    with pytest.raises(RuntimeError, match=r"^INVENTED-refusal$"):
        store.admit(None)
    # Nothing is half done: the ended session keeps its place and all it had,
    # and the store goes on with the lock free.
    assert asked == [old.key]
    assert store.count == 2
    assert old.key in held.answered and old.key in held.kept
    assert len(old.shapes) == 1
    assert holds_all(store, held, other, 2)
    # It is ended all the same: no look gives it back, and each look tries again.
    for how in LOOKS:
        with pytest.raises(RuntimeError, match=r"^INVENTED-refusal$"):
            look(store, old.key, how)
    assert store.count == 2 and holds_all(store, held, other, 2)
    refusing[0] = False
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert store.count == 2
    assert holds_nothing(store, held, old)
    assert holds_all(store, held, other, 2)


def test_a_failed_commit_after_the_pass_frees_only_its_own_new_place():
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    old = visitor(store, held, 1)
    clock.move(1800)
    other = visitor(store, held, 2)
    clock.move(TWO_HOURS - 1800)
    found = store.admit(None)
    assert isinstance(found, SessionKey) and found.created
    assert holds_nothing(store, held, old)
    store.release(found)  # its commit failed
    assert store.count == 1
    assert store.shapes(found.key).seat is None
    # The ended session stays ended, and the live one keeps all it had.
    assert holds_nothing(store, held, old)
    again = store.admit(old.key)
    assert isinstance(again, SessionKey) and again.created and again.key != old.key
    assert holds_all(store, held, other, 2)


def test_a_write_for_a_session_is_made_only_while_it_is_live():
    clock, held = Clock(), Held()
    store = timed(2, clock, held.forget_session)
    found = visitor(store, held, 1)
    writes: list[str] = []
    while_live = getattr(store, "while_live", lambda key, write: write(key))
    clock.move(TWO_HOURS - HALF_A_SECOND)
    while_live(found.key, writes.append)
    assert writes == [found.key]
    # The write is no request: it renewed nothing, and at two hours none is made.
    clock.move(HALF_A_SECOND)
    while_live(found.key, writes.append)
    while_live("INVENTED-unknown-key", writes.append)
    assert writes == [found.key]
    assert look(store, found.key, "seat") is None
    while_live(found.key, writes.append)
    assert writes == [found.key]
    assert holds_nothing(store, held, found)
