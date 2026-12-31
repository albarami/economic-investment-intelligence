"""Calendar activation needs independently returned reads, not changed expectations.

Invented inputs only. The real-register assertion reads tracked records only.
"""

from __future__ import annotations

import importlib
import json
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import custodian_tests_support  # noqa: F401
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.dated_events import EVENT_ORDER, EVENT_TABLE
from eii_custodian.publicdata.fetch.registry import Entry, load_registry

Reading = tuple[str, str, str] | None
ReadRows = dict[tuple[str, str], tuple[Reading, Reading]]
fixture = importlib.import_module("calendar_complete_fixture")

ROOT = Path(__file__).resolve().parents[2]
PARTS = (
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "(imports)"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_METHOD"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_WRITER"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_TABLE"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_KEYS"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_TABLES"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "EVENT_ORDER"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_parse_event_snapshot"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_event_calendar"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_row_period"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "dated_event_rows"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "check_event_sources"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "emit_table"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_EVENT_STAMP"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_event_instant"),
    ("custodian/src/eii_custodian/publicdata/dated_events.py", "_check_event_dates"),
    ("custodian/src/eii_custodian/release/producer.py", "_DATED_EVENT_TABLE"),
    ("custodian/src/eii_custodian/release/producer.py", "_DATED_EVENT_METHOD"),
    ("custodian/src/eii_custodian/release/producer.py", "_DATED_EVENT_WRITER"),
    ("custodian/src/eii_custodian/release/producer.py", "_DATED_EVENT_TRANSFORM"),
    ("custodian/src/eii_custodian/release/producer.py", "dated_event_transform"),
)


READ = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9_.-]*), ([A-Za-z][A-Za-z0-9 ._-]*), ([a-f0-9]{12,64})"
)


def reading(cell: str) -> Reading:
    if cell == "due":
        return None
    match = READ.fullmatch(cell)
    if match is None:
        raise ValueError("calendar_read_record_invalid")
    return match[1], match[2], match[3]


def token(text: str, value: str) -> bool:
    return (
        re.search(r"(?<![\w.-])" + re.escape(value) + r"(?![\w.-])", text) is not None
    )


def ledger_approved(read: Reading, progress: str) -> bool:
    if read is None:
        return False
    job, maker, digest = read
    rows = [
        line
        for line in progress.splitlines()
        if line.startswith("|") and token(line, job)
    ]
    if not rows:
        return False
    for row in rows:
        hashes = re.findall(r"(?<![\w.-])[a-f0-9]{12,64}(?![\w.-])", row)
        if (
            not token(row, maker)
            or not any(h.startswith(digest) or digest.startswith(h) for h in hashes)
            or not token(row, "APPROVED")
            or token(row, "REJECTED")
        ):
            raise ValueError("calendar_read_record_invalid")
    return True


def item_record(items: str) -> tuple[str, ReadRows, Reading]:
    headings = list(re.finditer(r"^## OI-597(?: — [^\n]+)?$", items, re.M))
    if len(headings) != 1 or len(re.findall(r"^- ID: OI-597$", items, re.M)) != 1:
        raise ValueError("calendar_read_record_invalid")
    rest = items[headings[0].end() :]
    section = re.split(r"^## ", rest, maxsplit=1, flags=re.M)[0]
    states = re.findall(r"^- TYPE: (OPEN|CLOSED)$", section, re.M)
    closures = re.findall(r"^- FINDING CLOSURE: (.*)$", section, re.M)
    if len(states) != 1 or len(closures) != 1:
        raise ValueError("calendar_read_record_invalid")
    table = [line for line in section.splitlines() if line.startswith("|")]
    if table[:2] != ["| File | Part | First read | Second read |", "|---|---|---|---|"]:
        raise ValueError("calendar_read_record_invalid")
    rows: ReadRows = {}
    for line in table[2:]:
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != 6 or cells[0] or cells[-1]:
            raise ValueError("calendar_read_record_invalid")
        file, part, first, second = cells[1:-1]
        key = (
            file.removeprefix("`").removesuffix("`"),
            part.removeprefix("`").removesuffix("`"),
        )
        if key in rows:
            raise ValueError("calendar_read_record_invalid")
        rows[key] = (reading(first), reading(second))
    if set(rows) != set(PARTS):
        raise ValueError("calendar_read_record_invalid")
    return states[0], rows, reading(closures[0])


def reads_complete(items: str, progress: str) -> bool:
    state, rows, closure = item_record(items)
    complete = ledger_approved(closure, progress)
    for first, second in rows.values():
        if (
            first is not None
            and second is not None
            and (first[0] == second[0] or first[1].casefold() == second[1].casefold())
        ):
            raise ValueError("calendar_read_record_invalid")
        first_ok = ledger_approved(first, progress)
        second_ok = ledger_approved(second, progress)
        complete = complete and first_ok and second_ok
    if state == "CLOSED" and not complete:
        raise ValueError("calendar_read_record_invalid")
    return complete


def validate_calendars(entries: Sequence[Entry], items: str, progress: str) -> None:
    keys = {entry.key for entry in entries}
    for key in EVENT_ORDER:
        if key not in keys:
            raise ValueError(f"calendar_key_missing:{key}")
    complete = reads_complete(items, progress)
    for entry in entries:
        if (
            (entry.key in EVENT_ORDER or EVENT_TABLE in entry.release_tables)
            and not entry.skip_reason
            and not complete
        ):
            raise ValueError(f"calendar_on_before_reads:{entry.key}")


def invented_record(*, due: bool = False) -> tuple[str, str]:
    """An item and ledger with a separate returned read for each part and maker."""
    lines = [
        "## OI-597 — Calendar code reads",
        "- ID: OI-597",
        "- TYPE: OPEN",
        "- FINDING CLOSURE: " + ("due" if due else "SYN-10-a, MakerA, " + "a" * 12),
        "| File | Part | First read | Second read |",
        "|---|---|---|---|",
    ]
    ledger = []
    for index, (file, part) in enumerate(PARTS):
        first = f"SYN-{index}-a, MakerA, " + "a" * 12
        second = f"SYN-{index}-b, MakerB, " + "b" * 12
        lines.append(f"| `{file}` | `{part}` | {first} | {'due' if due else second} |")
        ledger.extend(
            [
                f"| SYN-{index}-a | MakerA | {'a' * 64} | APPROVED |",
                f"| SYN-{index}-b | MakerB | {'b' * 64} | APPROVED |",
            ]
        )
    return "\n".join(lines) + "\n", "\n".join(ledger) + "\n"


@cache
def calendar_entries() -> tuple[Entry, ...]:
    return tuple(entry for entry in load_registry() if entry.key in EVENT_ORDER)


def calendars(*active: str) -> tuple[Entry, ...]:
    return tuple(
        replace(
            entry,
            skip_reason="" if entry.key in active else "SYN-held",
            release_tables=(EVENT_TABLE,),
        )
        for entry in calendar_entries()
    )


@pytest.mark.parametrize("key", EVENT_ORDER)
def test_R6_calendar_on_before_reads(key: str) -> None:
    item, ledger = invented_record(due=True)
    with pytest.raises(ValueError, match=f"^calendar_on_before_reads:{key}$"):
        validate_calendars(calendars(key), item, ledger)


def test_R6_third_calendar_on_before_reads() -> None:
    item, ledger = invented_record(due=True)
    third = replace(calendars()[0], key="SYN-third", skip_reason="")
    with pytest.raises(ValueError, match=r"^calendar_on_before_reads:SYN-third$"):
        validate_calendars((*calendars(), third), item, ledger)


@pytest.mark.parametrize("key", EVENT_ORDER)
def test_R6_missing_key(key: str) -> None:
    item, ledger = invented_record()
    with pytest.raises(ValueError, match=f"^calendar_key_missing:{key}$"):
        validate_calendars(tuple(e for e in calendars() if e.key != key), item, ledger)


FAULTS = (
    "missing-item",
    "duplicate-item",
    "duplicate-id",
    "closed-due",
    "missing-part",
    "duplicate-part",
    "unknown-part",
    "bad-cell",
    "same-read",
    "same-maker",
    "wrong-maker",
    "wrong-sum",
    "rejected",
    "partial-approved",
    "missing-type",
    "missing-finding",
    "bad-finding",
    "wrong-header",
)


def broken_record(fault: str) -> tuple[str, str]:
    item, ledger = invented_record()
    match fault:
        case "missing-item":
            item = item.replace("OI-597", "OI-598")
        case "duplicate-item":
            item += item
        case "duplicate-id":
            item += "- ID: OI-597\n"
        case "closed-due":
            item = item.replace("TYPE: OPEN", "TYPE: CLOSED").replace(
                "SYN-0-b, MakerB, " + "b" * 12, "due"
            )
        case "missing-part":
            item = "\n".join(
                line for line in item.splitlines() if "`dated_event_rows`" not in line
            )
        case "duplicate-part":
            item += (
                next(line for line in item.splitlines() if "`dated_event_rows`" in line)
                + "\n"
            )
        case "unknown-part":
            item = item.replace("`dated_event_rows`", "`SYN-unknown`")
        case "bad-cell":
            item = item.replace("SYN-0-a, MakerA, " + "a" * 12, "done")
        case "same-read":
            item = item.replace(
                "SYN-0-b, MakerB, " + "b" * 12, "SYN-0-a, MakerA, " + "a" * 12
            )
        case "same-maker":
            item = item.replace("SYN-0-b, MakerB", "SYN-0-b, MakerA")
        case "wrong-maker":
            ledger = ledger.replace("SYN-0-a | MakerA", "SYN-0-a | MakerC")
        case "wrong-sum":
            ledger = ledger.replace("a" * 64, "c" * 64, 1)
        case "rejected":
            ledger = ledger.replace("APPROVED", "REJECTED", 1)
        case "partial-approved":
            ledger = ledger.replace("APPROVED", "APPROVEDLY", 1)
        case "missing-type":
            item = item.replace("- TYPE: OPEN", "")
        case "missing-finding":
            item = "\n".join(
                line for line in item.splitlines() if "FINDING CLOSURE" not in line
            )
        case "bad-finding":
            item = item.replace(
                "- FINDING CLOSURE: SYN-10-a, MakerA, " + "a" * 12,
                "- FINDING CLOSURE: done",
            )
        case "wrong-header":
            item = item.replace("First read", "Tick")
    return item, ledger


@pytest.mark.parametrize("fault", FAULTS)
def test_R6_invalid_record(fault: str) -> None:
    item, ledger = broken_record(fault)
    with pytest.raises(ValueError, match=r"^calendar_read_record_invalid$"):
        validate_calendars(calendars(), item, ledger)


def test_R6_absent_ledger_is_still_due() -> None:
    item, _ = invented_record()
    validate_calendars(calendars(), item, "")
    with pytest.raises(
        ValueError, match=f"^calendar_on_before_reads:{EVENT_ORDER[0]}$"
    ):
        validate_calendars(calendars(EVENT_ORDER[0]), item, "")


def test_R6_finding_still_due() -> None:
    item, ledger = invented_record()
    item = item.replace(
        "- FINDING CLOSURE: SYN-10-a, MakerA, " + "a" * 12, "- FINDING CLOSURE: due"
    )
    with pytest.raises(
        ValueError, match=f"^calendar_on_before_reads:{EVENT_ORDER[0]}$"
    ):
        validate_calendars(calendars(EVENT_ORDER[0]), item, ledger)


def test_R6_all_reads_and_finding_approved() -> None:
    item, ledger = invented_record()
    validate_calendars(calendars(*EVENT_ORDER), item, ledger)
    validate_calendars(
        calendars(*EVENT_ORDER), item.replace("TYPE: OPEN", "TYPE: CLOSED"), ledger
    )


@settings(max_examples=40, derandomize=True)
@given(
    index=st.integers(0, len(PARTS) - 1),
    cell=st.sampled_from(["done", "undue", "due-now", "", "x" * 1000]),
)
def test_R6_cell_grammar_generated(index: int, cell: str) -> None:
    item, ledger = invented_record()
    item = item.replace(f"SYN-{index}-b, MakerB, " + "b" * 12, cell)
    with pytest.raises(ValueError, match=r"^calendar_read_record_invalid$"):
        validate_calendars(calendars(), item, ledger)


def test_R2_real_register_and_R3_real_item() -> None:
    validate_calendars(
        load_registry(),
        (ROOT / "OPEN_ITEMS.md").read_text(),
        (ROOT / "PROGRESS.md").read_text(),
    )


@pytest.mark.parametrize("enabled", [False, True], ids=["off", "first-on-control"])
def test_R4_build_and_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, enabled: bool
) -> None:
    events = importlib.import_module("custodian.tests.test_s4_t08_dated_events")
    context = importlib.import_module(
        "custodian.tests.test_production_adapters"
    ).context
    from licence_release_fixture import prepare_inputs, undated_row_reviewed

    from eii_custodian.publicdata.assembly_io import read_object
    from eii_custodian.publicdata.dated_events import emit_table
    from eii_custodian.release import producer

    # Both invented pages are selected even when their real registry rows are off.
    events._ready(tmp_path, monkeypatch)
    entries = calendar_entries()
    if enabled:
        entries = (events._entry(EVENT_ORDER[0]), entries[1])
    build = context(tmp_path, entries)
    build.reviewed_selections()
    emit_table(build)
    phase = read_object(tmp_path, "assembly/reviewed_selections.json")
    assert (EVENT_TABLE in build.tables) == enabled
    assert (EVENT_TABLE in phase.get("tables", {})) == enabled
    assert bool(build.source_tables) == enabled
    if not enabled:
        assert not phase.get("dated_event_sources", [])
        assert not any(key in phase.get("source_chain", {}) for key in EVENT_ORDER)
        assert not any(
            key in phase.get("table_sources", {}).get(EVENT_TABLE, [])
            for key in EVENT_ORDER
        )
    else:
        assert build.table_sources[EVENT_TABLE] == {EVENT_ORDER[0]}
    if enabled:
        return
    candidate = tmp_path / "INVENTED-candidate"
    prepare_inputs(candidate)
    with undated_row_reviewed():
        document = producer.prepare(candidate)
    assert (EVENT_TABLE in {table["name"] for table in document["tables"]}) == enabled


# Every excluded provider path has a reason. Their program text is checked below.
def test_R5_provider_program_has_no_calendar_reader() -> None:
    assert len(fixture.PROVIDER_GETS) == 2
    assert len(fixture.PROVIDER_POSTS) == 2
    for reason in (*fixture.PROVIDER_GETS.values(), *fixture.PROVIDER_POSTS.values()):
        assert reason
    for file in (ROOT / "product/src").rglob("*"):
        if file.suffix not in {".py", ".sql"}:
            continue
        assert EVENT_TABLE not in file.read_text(), (
            f"calendar_read_by_served_path:{file}"
        )


def success(answer: Any, url: str) -> None:
    assert 200 <= answer.status_code < 300, (
        f"served_path_status:{url}:{answer.status_code}"
    )


CHANGING = re.compile(
    rb'(answer_id|error_id|session|shape_id|area_id|ts)":\s*"[^"]*"'
    rb"|[0-9a-f]{8}-[0-9a-f-]{27}|/polygon/[^\"/]+|\"[0-9a-f]{32}\""
)


def all_cases(running: Any) -> tuple[Any, list[tuple[str, str, object]]]:
    client = fixture.Client(running.app)
    cases = []
    for method, own, providers in (
        ("GET", fixture.get_cases(client), fixture.PROVIDER_GETS),
        ("POST", fixture.post_cases(client, running.rows), fixture.PROVIDER_POSTS),
    ):
        found = set(fixture.routes_of(running.app, method))
        assert found == set(own) | set(providers), (
            f"served_path_without_case:{method}:{found ^ (set(own) | set(providers))}"
        )
        print("ROUTES", method, sorted(found))
        for path in sorted(own):
            for case in own[path]:
                url, body = case if method == "POST" else (case, None)
                cases.append((method, url, body))
    other = [
        (path, method)
        for path, methods in fixture._walk(running.app.routes)
        for method in methods
        if method not in {"GET", "POST"}
    ]
    print("OTHER_METHODS", other)
    # Preparation above also takes real served paths through the same store spy/watch.
    assert not any(EVENT_TABLE in query for query in running.queries), (
        "calendar_read_by_served_path"
    )
    assert EVENT_TABLE + ".parquet" not in running.watch.seen(), (
        "calendar_read_by_served_path"
    )
    return client, cases


def ask_cases(
    running: Any, *, listed: bool
) -> tuple[
    Any, list[tuple[str, str, object]], dict[tuple[str, str], tuple[int, bytes]]
]:
    client, cases = all_cases(running)
    answers = {}
    for method, url, body in cases:
        before = len(running.queries)
        answer = fixture.ask(client, method, url, body)
        opened = running.watch.seen()
        queries = running.queries[before:]
        assert not any(EVENT_TABLE in query for query in queries), (
            f"calendar_read_by_served_path:{url}:query"
        )
        success(answer, url)
        assert (EVENT_TABLE.encode() in answer.content) == (
            listed and url == "/api/release"
        ), f"calendar_named_by_served_path:{url}"
        assert ((EVENT_TABLE + ".parquet") in opened) == (
            listed and url == "/health"
        ), f"calendar_read_by_served_path:{url}:file"
        if url == "/health":
            assert set(opened) == {
                name + ".parquet" for name in running.rows if name != "release_manifest"
            }
        shown = "/api/answers/ID/events" if "/events" in url else url
        print(
            "CASE",
            json.dumps(
                dict(
                    method=method,
                    url=shown,
                    status=answer.status_code,
                    queries=len(queries),
                    calendar_opens=opened.get(EVENT_TABLE + ".parquet", 0),
                )
            ),
        )
        answers[method, url] = answer.status_code, CHANGING.sub(b"*", answer.content)
    assert not (running.folder.parent / "egress-attempts.txt").exists(), (
        "provider_attempt"
    )
    return client, cases, answers


@pytest.fixture
def complete_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., Any]]:
    import socket

    def denied(*args: object, **kwargs: object) -> None:
        (tmp_path / "egress-attempts.txt").write_text("provider_attempt\n")
        raise AssertionError("provider_attempt")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    apps = []

    def build(*, calendar: bool) -> Any:
        running = fixture.build_complete_app(tmp_path, calendar=calendar)
        apps.append(running)
        return running

    yield build
    for running in reversed(apps):
        running.close()


def test_R5_control_start(complete_app: Callable[..., Any]) -> None:
    running = complete_app(calendar=True)
    print("ARM listed: opened at start", running.at_start)
    assert running.at_start.get(EVENT_TABLE + ".parquet", 0) > 0, (
        "calendar_watch_missed_start"
    )
    assert EVENT_TABLE in running.rows


def test_R5_questions(complete_app: Callable[..., Any]) -> None:
    running = complete_app(calendar=True)
    ask_cases(running, listed=True)


def test_R5_as_in_fifteen(complete_app: Callable[..., Any]) -> None:
    running = complete_app(calendar=False)
    print("ARM never_listed: opened at start", running.at_start)
    assert EVENT_TABLE not in running.rows
    assert EVENT_TABLE + ".parquet" not in running.at_start
    ask_cases(running, listed=False)


def test_R5_taken_away(complete_app: Callable[..., Any]) -> None:
    running = complete_app(calendar=True)
    client, cases, before = ask_cases(running, listed=True)
    (running.folder / "tables" / (EVENT_TABLE + ".parquet")).rename(
        running.folder.parent / "aside.parquet"
    )
    changed = {}
    for method, url, body in cases:
        answer = fixture.ask(client, method, url, body)
        actual = answer.status_code, CHANGING.sub(b"*", answer.content)
        if url == "/health":
            assert answer.status_code == 503, "removed_calendar_health_not_refused"
        else:
            success(answer, url)
            assert actual == before[method, url], (
                f"calendar_removal_changed_answer:{url}"
            )
        if actual != before[method, url]:
            changed[url] = answer.status_code
    assert changed == {"/health": 503}, "removed_calendar_answers"
    assert not (running.folder.parent / "egress-attempts.txt").exists(), (
        "provider_attempt"
    )
    print("ARM file_removed: differences", changed)


def test_R5_old_control_must_fail(tmp_path: Path) -> None:
    build_fixture_app = importlib.import_module(
        "product.tests.public_opening_server"
    ).build_fixture_app
    tmp_path.mkdir(exist_ok=True)
    app, store, ledger = build_fixture_app(tmp_path, fixture._web(tmp_path / "web"))
    try:
        client = fixture.Client(app)
        for url, expected in (("/health", 503), ("/api/building-heights", 404)):
            answer = client.get(url)
            print("ARM old_fixture", url, answer.status_code)
            assert answer.status_code == expected
            with pytest.raises(
                AssertionError, match=f"served_path_status:{url}:{expected}"
            ):
                success(answer, url)
    finally:
        app.state.release_mount.plot_index.stop()
        ledger.close()
        store.close()


def observed_refusal(call: Callable[[], object]) -> tuple[type[Exception], str] | None:
    """Compare a guard's exact refusal even if its deletion exposes a native error."""
    try:
        call()
    except Exception as error:
        return type(error), str(error)
    return None


@pytest.mark.parametrize("fault", FAULTS)
def test_R6_refusal_branch(fault: str) -> None:
    item, ledger = broken_record(fault)
    assert observed_refusal(lambda: validate_calendars(calendars(), item, ledger)) == (
        ValueError,
        "calendar_read_record_invalid",
    )


def test_R6_malformed_table_row() -> None:
    item, ledger = invented_record()
    item = item.replace("| `EVENT_METHOD` |", "| `EVENT_METHOD` | unexpected |")
    assert observed_refusal(lambda: validate_calendars(calendars(), item, ledger)) == (
        ValueError,
        "calendar_read_record_invalid",
    )


def test_R6_same_maker_consistent_ledger() -> None:
    item, ledger = invented_record()
    item = item.replace("SYN-0-b, MakerB", "SYN-0-b, MakerA")
    ledger = ledger.replace("SYN-0-b | MakerB", "SYN-0-b | MakerA")
    with pytest.raises(ValueError, match=r"^calendar_read_record_invalid$"):
        validate_calendars(calendars(), item, ledger)


@pytest.mark.parametrize("word", ["due", "OPEN", "CLOSED", "APPROVED", "REJECTED"])
def test_R6_closed_word_boundaries(word: str) -> None:
    assert token("| " + word + " |", word)
    for near in ("X" + word, word + "X", "X-" + word, word + "-X"):
        assert not token("| " + near + " |", word)


@pytest.mark.parametrize("digest", ["a" * 11, "a" * 65, "A" * 12, "g" * 12])
def test_R6_hash_grammar(digest: str) -> None:
    with pytest.raises(ValueError, match=r"^calendar_read_record_invalid$"):
        reading("SYN-job, MakerA, " + digest)


def test_R5_uncovered_admitted_tool(
    complete_app: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_product.api import tools as api_tools

    running = complete_app(calendar=True)
    monkeypatch.setattr(api_tools, "POINT_KEY", "INVENTED-uncovered-tool")
    with pytest.raises(AssertionError, match=r"^served_path_without_case$"):
        fixture.post_cases(fixture.Client(running.app), running.rows)


@pytest.mark.parametrize(
    "source",
    [
        "pass",
        "if tool not in (1,): pass",
        "if tool not in (UNKNOWN,): pass",
        "if tool not in (POINT_KEY,): pass\nif tool not in (POINT_KEY,): pass",
    ],
)
def test_R5_admission_expression_refusals(source: str) -> None:
    with pytest.raises(AssertionError, match=r"^served_path_without_case$"):
        fixture.admitted_tools(source)
