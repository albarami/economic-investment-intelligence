"""Bounded, locked admission with no fixation and no shared state.

A session without a request for two hours ends (decision 0273), and on a full
list the oldest visit that never came back makes room for a new visitor
(decision 0310): the cases below move a clock of their own and never wait by a
real one.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Thread
from time import sleep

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


def comes_back(store: SessionStore, found: SessionKey, how: str = "admit") -> None:
    """The visit shows its own live key in a later request (decision 0310 item 1)."""
    assert look(store, found.key, how) is found.shapes


def listed(store: SessionStore, found: SessionKey) -> bool:
    """Its key is still a live key of the store (the look renews)."""
    return store.shapes(found.key) is found.shapes


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, "3", None])
def test_bad_cap(cap):
    with pytest.raises(ConfigError):
        SessionStore(cap)


def test_admission_cap_no_fixation_no_eviction_restart():
    store = SessionStore(3)
    held = [store.admit("INVENTED-client") for _ in range(3)]
    assert len({s.key for s in held}) == 3
    # Each comes back once: a visit that came back is never ended for a new one.
    for one in held:
        comes_back(store, one)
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
    stayed = [store.admit(None), store.admit(None)]
    for one in stayed:
        comes_back(store, one)
    barrier = Barrier(2)

    def admit(_):
        barrier.wait()
        return store.admit(None)

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(admit, range(2)))
    # Decision 0310: the first to the last slot never came back, so the second
    # takes that very place. No fourth place is made and no other one is taken.
    assert all(isinstance(item, SessionKey) and item.created for item in result)
    assert sum(listed(store, item) for item in result) == 1
    assert all(listed(store, one) for one in stayed)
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
    comes_back(store, fresh)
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
    stayed = [store.admit(None), store.admit(None)]
    for one in stayed:
        comes_back(store, one)
    barrier = Barrier(2)
    seen: list[int] = []

    def failing(_):
        barrier.wait()
        found = store.admit(None)
        seen.append(store.count)
        if not isinstance(found, CapReached):
            store.release(found)
        return found

    def succeeding(_):
        barrier.wait()
        found = store.admit(None)
        seen.append(store.count)
        return found

    with ThreadPoolExecutor(2) as pool:
        if fail_first:
            lost, won = pool.submit(failing, 0), pool.submit(succeeding, 0)
        else:
            won, lost = pool.submit(succeeding, 0), pool.submit(failing, 0)
        # The third place is free or held by a visit that never came back, so
        # each first admission succeeds: none is refused and none asks again.
        for one in (won.result(), lost.result()):
            assert isinstance(one, SessionKey) and one.created
    assert max(seen) <= 3
    assert all(listed(store, one) for one in stayed)
    # The failed one gave back its own place alone. When it came second it had
    # taken the place of the other, which never came back (decision 0310): that
    # visit stays ended and the place is free.
    kept = listed(store, won.result())
    assert store.count == 2 + kept
    assert store.admit(won.result().key).created is not kept


def test_concurrent_last_slot_with_a_failed_commit():
    for turn in range(200):
        race_for_last_slot_with_a_failed_commit(turn % 2 == 0)


@pytest.mark.parametrize(
    ("order", "left"),
    [
        # The failing request takes the place of the other and gives it back.
        (("won", "lost", "release"), 2),
        # The failing request is over before the other one asks.
        (("lost", "release", "won"), 3),
        # The other takes the place first: the late release finds nothing.
        (("lost", "won", "release"), 3),
    ],
    ids=["success first", "failure first", "release last"],
)
def test_a_failed_commit_beside_a_success_in_each_order(order, left):
    store = SessionStore(3)
    stayed = [store.admit(None), store.admit(None)]
    for one in stayed:
        comes_back(store, one)
    go, done = ({step: Event() for step in order} for _ in range(2))
    found: dict[str, SessionKey | CapReached] = {}

    def take(name: str) -> None:
        assert go[name].wait(5)
        found[name] = store.admit(None)
        done[name].set()

    def failing() -> None:
        take("lost")
        assert go["release"].wait(5)
        store.release(found["lost"])
        done["release"].set()

    counts: list[int] = []
    with ThreadPoolExecutor(2) as pool:
        work = [pool.submit(failing), pool.submit(take, "won")]
        for step in order:
            go[step].set()
            assert done[step].wait(5), step
            counts.append(store.count)
        for one in work:
            one.result()
    won, lost = found["won"], found["lost"]
    assert isinstance(won, SessionKey) and won.created
    assert isinstance(lost, SessionKey) and lost.created and lost.key != won.key
    assert max(counts) == 3 and store.count == left
    assert store.shapes(lost.key).seat is None
    assert listed(store, won) is (left == 3)
    assert all(listed(store, one) for one in stayed)


def test_store_held_back_from_a_paused_failure_admits_after_release():
    store = SessionStore(3)
    stayed = [store.admit(None), store.admit(None)]
    for one in stayed:
        comes_back(store, one)
    holding, released = Event(), Event()
    paused: list[SessionKey] = []

    def failing():
        found = store.admit(None)
        paused.append(found)
        holding.set()
        released.wait()
        store.release(found)

    worker = Thread(target=failing)
    worker.start()
    try:
        holding.wait()
        # The paused request never came back: a new visitor takes that very
        # place (decision 0310), and the two that came back keep theirs.
        fresh = store.admit(None)
        assert isinstance(fresh, SessionKey) and fresh.created
        assert store.count == 3
        assert store.shapes(paused[0].key).seat is None
    finally:
        released.set()
        worker.join()
    # The late release finds a place that is no longer its own: nothing goes.
    assert store.count == 3
    assert listed(store, fresh) and all(listed(store, one) for one in stayed)
    # With every visit come back the list refuses, as before.
    assert isinstance(store.admit(None), CapReached)
    store.release(fresh)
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
    refuses (item 5); an ended key is an unknown key (item 6). Decision 0310
    amends item 5: a visit came back when its own live key was shown in a later
    request (item 1); on a full list, for a caller without a live key, the
    visit that never came back and whose first request is the oldest ends and
    the new one gets its place, exactly one for one admission, and never one
    that came back (item 2); with every visit come back the list refuses
    (item 3)."""
    clock = Clock()
    forgotten: list[str] = []
    store = timed(cap, clock, forgotten.append)
    handed: list[SessionKey] = []
    live: dict[str, float] = {}  # each listed session and its last request
    back: set[str] = set()  # the listed sessions that came back
    ended: list[str] = []

    def end(key: str) -> None:
        del live[key]
        back.discard(key)
        ended.append(key)

    def admission() -> None:
        for key in [k for k, last in live.items() if clock.now - last >= TWO_HOURS]:
            end(key)

    def newcomer(found: SessionKey | CapReached, shown: str | None) -> None:
        """A caller without a live key, after the ended sessions have gone."""
        # `handed` is in the order of the first requests.
        alone = [held.key for held in handed if held.key in live.keys() - back]
        full = len(live) >= cap
        assert isinstance(found, CapReached) == (full and not alone)
        if isinstance(found, CapReached):
            return
        if full:
            end(alone[0])
        assert found.created and found.key not in live and found.key != shown
        assert found.key not in {held.key for held in handed}
        live[found.key] = clock.now
        handed.append(found)

    for action, index in steps:
        if action == "wait":
            clock.move(WAITS[index % len(WAITS)])
        elif action == "new":
            admission()
            newcomer(store.admit(None), None)
        elif handed:
            chosen = handed[index % len(handed)]
            if action == "old":
                admission()
                found = store.admit(chosen.key)
                if chosen.key in live:
                    assert found.created is False and found.shapes is chosen.shapes
                    live[chosen.key] = clock.now
                    back.add(chosen.key)
                else:
                    newcomer(found, chosen.key)
            elif action == "look":
                if chosen.key in live and clock.now - live[chosen.key] >= TWO_HOURS:
                    end(chosen.key)
                found = store.shapes(chosen.key)
                if chosen.key in live:
                    assert found is chosen.shapes
                    live[chosen.key] = clock.now
                    back.add(chosen.key)
                else:
                    assert found.seat is None and found is not chosen.shapes
            else:
                store.release(chosen)
                if chosen.created:
                    live.pop(chosen.key, None)
                    back.discard(chosen.key)
        assert store.count == len(live) <= cap
        assert sorted(forgotten) == sorted(ended)
        # The mark of a visit that came back goes with it, however it ends.
        assert store._came_back == back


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
    for one in (first, second):
        comes_back(store, one)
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
    comes_back(store, fresh)
    assert isinstance(store.admit(None), CapReached)


def test_a_full_list_of_live_sessions_refuses_and_every_one_keeps_all():
    clock, held = Clock(), Held()
    store = timed(3, clock, held.forget_session)
    found = []
    for number in (1, 2, 3):
        found.append(visitor(store, held, number))
        comes_back(store, found[-1])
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
    for one in stayed:
        comes_back(store, one)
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
    # One takes the place that the ended session gave back. It never came
    # back, so the other takes that very place (decision 0310): both get in,
    # one after the other, and the two that came back are never touched.
    assert all(isinstance(item, SessionKey) and item.created for item in result), turn
    assert max(seen) <= 3 and store.count == 3
    assert forgotten[0] == left.key and len(forgotten) == 2
    assert forgotten[1] in {item.key for item in result}
    assert sum(listed(store, item) for item in result) == 1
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
    comes_back(store, other)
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
    # A question with the ended key is the question of a new visitor: it takes
    # the place of the newcomer, which never came back (decision 0310).
    assert forgotten == [old.key] + ([result["new"].key] if how == "admit" else [])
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


# Decision 0310, written from the record: the places of the public service.
PLACES = 1_000
UNKNOWN = "INVENTED-unknown-key"


def remembering(held: Held) -> tuple[list[str], object]:
    """The keys that the store asked to forget, in order, beside the real call."""
    forgotten: list[str] = []

    def forget(key: str) -> None:
        forgotten.append(key)
        held.forget_session(key)

    return forgotten, forget


def full_list(store: SessionStore, held: Held, clock: Clock, cap: int):
    """A full list; each visit came ten minutes after the one before it."""
    found = []
    for number in range(1, cap + 1):
        found.append(visitor(store, held, number))
        clock.move(600)
    return found


@pytest.mark.parametrize("shown", [None, UNKNOWN], ids=["no-key", "unknown-key"])
def test_the_oldest_visit_that_never_came_back_makes_room_and_no_other(shown):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(4, clock, forget)
    found = full_list(store, held, clock, 4)
    fresh = store.admit(shown)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert fresh.key not in {one.key for one in found} | {shown}
    # Exactly one ended for this one admission: the oldest, with all it had.
    assert forgotten == [found[0].key]
    assert store.count == 4
    assert holds_nothing(store, held, found[0])
    assert set(held.answered) == set(held.kept) == {one.key for one in found[1:]}
    for number, one in enumerate(found[1:], 2):
        assert holds_all(store, held, one, number)
    assert len(fresh.shapes) == 0 and listed(store, fresh)


@pytest.mark.parametrize("how", LOOKS)
def test_the_oldest_came_back_so_a_younger_one_makes_room(how):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    oldest, younger, youngest = full_list(store, held, clock, 3)
    comes_back(store, oldest, how)
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [younger.key]
    assert holds_nothing(store, held, younger)
    # Two more newcomers: the youngest goes, then the first newcomer itself;
    # the one that came back is passed over each time.
    second, third = store.admit(None), store.admit(None)
    assert isinstance(second, SessionKey) and isinstance(third, SessionKey)
    assert forgotten == [younger.key, youngest.key, fresh.key]
    assert holds_nothing(store, held, youngest)
    assert holds_all(store, held, oldest, 1)
    assert store.count == 3


@pytest.mark.parametrize("how", LOOKS)
def test_the_oldest_came_back_before_the_younger_ones_arrived(how):
    # It is the first of the list by its first and by its last request.
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    oldest = visitor(store, held, 1)
    comes_back(store, oldest, how)
    clock.move(600)
    younger = visitor(store, held, 2)
    clock.move(600)
    youngest = visitor(store, held, 3)
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [younger.key]
    assert holds_nothing(store, held, younger)
    assert holds_all(store, held, oldest, 1) and holds_all(store, held, youngest, 3)
    assert store.count == 3


@pytest.mark.parametrize(
    "idle_look",
    [
        lambda store, key: store.shapes(key, "INVENTED-foreign-seat"),
        lambda store, key: store.shapes(UNKNOWN),
        lambda store, key: store.shapes(UNKNOWN, key),
    ],
    ids=["foreign-seat", "unknown-key", "unknown-key-own-seat"],
)
def test_a_look_that_is_not_the_visits_own_is_no_coming_back(idle_look):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    oldest, younger, youngest = full_list(store, held, clock, 3)
    assert idle_look(store, oldest.key).seat is None
    comes_back(store, younger)
    comes_back(store, youngest)
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [oldest.key]
    assert holds_nothing(store, held, oldest)
    assert holds_all(store, held, younger, 2) and holds_all(store, held, youngest, 3)


@pytest.mark.parametrize("how", LOOKS)
def test_an_ended_key_that_is_shown_again_is_no_coming_back(how):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    gone = visitor(store, held, 1)
    comes_back(store, gone, how)
    clock.move(TWO_HOURS)
    stayed = [visitor(store, held, 2), visitor(store, held, 3)]
    assert forgotten == [gone.key]
    for one in stayed:
        comes_back(store, one)
    # The ended key is shown again, by a look and then with a question: the new
    # visit that it gets has a key of its own and has not come back.
    assert store.shapes(gone.key).seat is None
    again = store.admit(gone.key)
    assert isinstance(again, SessionKey) and again.created and again.key != gone.key
    assert store.shapes(gone.key, gone.key).seat is None
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [gone.key, again.key]
    assert store.shapes(again.key).seat is None
    assert holds_all(store, held, stayed[0], 2) and holds_all(store, held, stayed[1], 3)


@pytest.mark.parametrize("how", LOOKS)
def test_once_come_back_a_visit_stays_so_until_it_ends(how):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(2, clock, forget)
    first = visitor(store, held, 1)
    comes_back(store, first, how)
    clock.move(TWO_HOURS - HALF_A_SECOND)
    second = visitor(store, held, 2)
    # Many newcomers later the first still holds all: each took the other place.
    for _ in range(5):
        assert isinstance(store.admit(None), SessionKey)
    assert second.key in forgotten and first.key not in forgotten
    assert held.answered.get(first.key) == {"INVENTED-fact-1": "INVENTED"}
    # At its two hours it ends, and its new visit has not come back.
    clock.move(HALF_A_SECOND)
    again = store.admit(first.key)
    assert isinstance(again, SessionKey) and again.created and again.key != first.key
    assert forgotten[-1] == first.key
    assert isinstance(store.admit(None), SessionKey)
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert again.key in forgotten and store.count == 2


def test_with_every_visit_come_back_a_new_visitor_is_refused_and_nothing_goes():
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    found = []
    for number, how in enumerate(LOOKS, 1):
        found.append(visitor(store, held, number))
        comes_back(store, found[-1], how)
        clock.move(600)
    # The oldest is one second short of two hours: every one is live.
    clock.move(TWO_HOURS - 1800 - 1)
    for shown in (None, UNKNOWN):
        assert isinstance(store.admit(shown), CapReached)
    assert forgotten == [] and store.count == 3
    assert set(held.answered) == set(held.kept) == {one.key for one in found}
    assert all(len(one.shapes) == 1 for one in found)
    # One second later the oldest has ended by time: a new visitor gets in.
    clock.move(1)
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [found[0].key] and store.count == 3
    assert holds_nothing(store, held, found[0])
    assert holds_all(store, held, found[1], 2) and holds_all(store, held, found[2], 3)


def test_three_thousand_clients_without_a_cookie_beside_three_who_came_back():
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(PLACES, clock, forget)
    stayed = [visitor(store, held, number) for number in (1, 2, 3)]
    for one, how in zip(stayed, LOOKS, strict=True):
        comes_back(store, one, how)
    arrived = []
    for number in range(4, 3004):
        clock.move(1)
        arrived.append(visitor(store, held, number))
        assert len(held.answered) == len(held.kept) == store.count <= PLACES
    # Each one beyond the places took the place of the oldest without a return.
    assert store.count == PLACES
    assert forgotten == [one.key for one in arrived[: 3003 - PLACES]]
    assert (
        set(held.answered)
        == set(held.kept)
        == ({one.key for one in stayed} | {one.key for one in arrived[3003 - PLACES :]})
    )
    for number, one in enumerate(stayed, 1):
        assert holds_all(store, held, one, number)


def test_many_new_visitors_at_once_on_a_full_list_each_take_one_place():
    for turn in range(50):
        clock, held = Clock(), Held()
        forgotten, forget = remembering(held)
        store = timed(4, clock, forget)
        found = full_list(store, held, clock, 4)
        comes_back(store, found[0])
        comes_back(store, found[2])
        barrier = Barrier(8)
        seen: list[int] = []

        def admit(_, barrier=barrier, store=store, seen=seen):
            barrier.wait()
            fresh = store.admit(None)
            seen.append(store.count)
            return fresh

        with ThreadPoolExecutor(8) as pool:
            result = list(pool.map(admit, range(8)))
        assert all(isinstance(one, SessionKey) and one.created for one in result), turn
        assert len({one.key for one in result}) == 8
        assert max(seen) <= 4 and store.count == 4
        # Eight admissions, eight ends: the two without a return first, then
        # six of the newcomers themselves; never one that came back.
        assert len(forgotten) == len(set(forgotten)) == 8
        assert forgotten[:2] == [found[1].key, found[3].key]
        assert set(forgotten[2:]) < {one.key for one in result}
        assert sum(listed(store, one) for one in result) == 2
        assert holds_all(store, held, found[0], 1) and holds_all(
            store, held, found[2], 3
        )
        assert len(held.answered) <= 4 and len(held.kept) <= 4


@pytest.mark.parametrize("how", LOOKS)
def test_a_visit_that_comes_back_while_it_makes_room_is_ended_whole(how):
    # The new visitor is held inside the end of the chosen visit until that
    # visit's own request has started: it gets nothing back.
    clock, held = Clock(), Held()
    reached, started = Event(), Event()
    forgotten: list[str] = []

    def forget(key: str) -> None:
        forgotten.append(key)
        reached.set()
        assert started.wait(30)
        held.forget_session(key)

    store = timed(2, clock, forget)
    chosen = visitor(store, held, 1)
    other = visitor(store, held, 2)
    comes_back(store, other)
    result: dict[str, object] = {}

    def newcomer() -> None:
        try:
            result["new"] = store.admit(None)
        finally:
            reached.set()

    def returning() -> None:
        started.set()
        result["old"] = look(store, chosen.key, how)

    first, second = Thread(target=newcomer), Thread(target=returning)
    first.start()
    try:
        assert reached.wait(30)
        # The newcomer stands inside the end of the visit that never came back.
        assert forgotten == [chosen.key]
        second.start()
        second.join()
    finally:
        started.set()
        first.join()
    assert isinstance(result["new"], SessionKey) and result["new"].created
    assert result["old"] is None
    # Its question with the ended key is that of a new visitor, which takes
    # the place of the newcomer in turn; a look takes no place.
    assert forgotten == [chosen.key] + ([result["new"].key] if how == "admit" else [])
    assert store.count == 2
    assert holds_nothing(store, held, chosen)
    assert holds_all(store, held, other, 2)


def renewed_or_ended_whole(store, held, forgotten, chosen, other, new, back, how):
    """The chosen visit came back first or the newcomer did; never half of each."""
    assert store.count == 2
    if back is chosen.shapes:
        # It came back first: renewed whole, never ended for the newcomer.
        assert isinstance(new, CapReached)
        assert forgotten == []
        assert holds_all(store, held, chosen, 1)
    else:
        # The newcomer came first: ended whole, and the look found nothing.
        assert back is None
        assert isinstance(new, SessionKey) and new.created
        # A question with the ended key took the newcomer's place in turn.
        assert forgotten == [chosen.key] + ([new.key] if how == "admit" else [])
        assert holds_nothing(store, held, chosen)
    assert holds_all(store, held, other, 2)


def race_of_a_visit_that_comes_back_with_a_newcomer(turn: int, how: str) -> None:
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(2, clock, forget)
    chosen = visitor(store, held, 1)
    other = visitor(store, held, 2)
    comes_back(store, other)
    barrier = Barrier(2)

    def newcomer():
        barrier.wait()
        return store.admit(None)

    def returning():
        barrier.wait()
        return look(store, chosen.key, how)

    with ThreadPoolExecutor(2) as pool:
        if turn % 2:
            came, fresh = pool.submit(returning), pool.submit(newcomer)
        else:
            fresh, came = pool.submit(newcomer), pool.submit(returning)
        new, back = fresh.result(), came.result()
    renewed_or_ended_whole(store, held, forgotten, chosen, other, new, back, how)


@pytest.mark.parametrize("how", LOOKS)
def test_a_visit_that_comes_back_beside_a_newcomer_is_renewed_or_ended_whole(how):
    for turn in range(400):
        race_of_a_visit_that_comes_back_with_a_newcomer(turn, how)


@pytest.mark.parametrize("how", LOOKS)
def test_a_visit_that_comes_back_while_a_newcomer_waits_for_the_lock(how):
    # A write of another visit holds the lock. The visit that would make room
    # asks for the lock first, the newcomer after it: whoever gets it first,
    # the choice is made under the lock, from what is true then.
    for _turn in range(20):
        clock, held = Clock(), Held()
        forgotten, forget = remembering(held)
        store = timed(2, clock, forget)
        chosen = visitor(store, held, 1)
        other = visitor(store, held, 2)
        comes_back(store, other)
        holding, free = Event(), Event()

        def write(_key: str, holding=holding, free=free) -> None:
            holding.set()
            assert free.wait(30)

        holder = Thread(target=store.while_live, args=(other.key, write))
        holder.start()
        with ThreadPoolExecutor(2) as pool:
            try:
                assert holding.wait(30)
                came = pool.submit(look, store, chosen.key, how)
                # Two short real waits, only to put the two in this order at the lock.
                sleep(0.01)
                fresh = pool.submit(store.admit, None)
                sleep(0.01)
            finally:
                free.set()
                holder.join()
            new, back = fresh.result(), came.result()
        renewed_or_ended_whole(store, held, forgotten, chosen, other, new, back, how)


def test_a_callback_that_raises_keeps_the_visit_that_should_make_room():
    clock, held = Clock(), Held()
    refusing = [True]
    asked: list[str] = []

    def forget(key: str) -> None:
        asked.append(key)
        if refusing[0]:
            raise RuntimeError("INVENTED-refusal")
        held.forget_session(key)

    store = timed(2, clock, forget)
    chosen = visitor(store, held, 1)
    other = visitor(store, held, 2)
    with pytest.raises(RuntimeError, match=r"^INVENTED-refusal$"):
        store.admit(None)
    # Nobody was admitted in its place: it stays listed, live and whole.
    assert asked == [chosen.key]
    assert store.count == 2
    assert set(held.answered) == set(held.kept) == {chosen.key, other.key}
    assert len(chosen.shapes) == 1 and len(other.shapes) == 1
    refusing[0] = False
    assert holds_all(store, held, chosen, 1)
    # That look was its coming back: now the other one makes room.
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert asked == [chosen.key, other.key]
    assert store.count == 2
    assert holds_nothing(store, held, other)
    assert holds_all(store, held, chosen, 1)


def test_a_failed_commit_after_a_visit_made_room_frees_only_its_own_place():
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(3, clock, forget)
    chosen, second, third = full_list(store, held, clock, 3)
    found = store.admit(None)
    assert isinstance(found, SessionKey) and found.created
    assert forgotten == [chosen.key]
    store.release(found)  # its commit failed
    assert store.count == 2
    assert store.shapes(found.key).seat is None
    # The visit that made room stays ended, and no other one went.
    assert forgotten == [chosen.key]
    assert holds_nothing(store, held, chosen)
    assert holds_all(store, held, second, 2) and holds_all(store, held, third, 3)
    again = store.admit(chosen.key)
    assert isinstance(again, SessionKey) and again.created and again.key != chosen.key
    assert store.count == 3


@pytest.mark.parametrize("how", LOOKS)
def test_a_visit_that_made_room_is_an_unknown_key_to_its_own_next_request(how):
    clock, held = Clock(), Held()
    forgotten, forget = remembering(held)
    store = timed(2, clock, forget)
    chosen = visitor(store, held, 1)
    other = visitor(store, held, 2)
    comes_back(store, other)
    writes: list[str] = []
    store.while_live(chosen.key, writes.append)
    assert writes == [chosen.key]
    fresh = store.admit(None)
    assert isinstance(fresh, SessionKey) and fresh.created
    assert forgotten == [chosen.key]
    # As after two hours: no write is made for it, and no look gives it back.
    store.while_live(chosen.key, writes.append)
    assert writes == [chosen.key]
    comes_back(store, fresh)
    assert look(store, chosen.key, how) is None
    assert holds_nothing(store, held, chosen)
    again = store.admit(chosen.key)
    assert isinstance(again, CapReached)
    assert store.count == 2 and holds_all(store, held, other, 2)
