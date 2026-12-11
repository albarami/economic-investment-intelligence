"""Build-date, link, offline and closed-failure tests for the places proof."""

from __future__ import annotations

import ast
import os
import socket
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    ROOT,
    Slot,
    check,
    load_module,
    module_sha,
    reason,
    run,
    shell,
    write_receipt,
)
from test_places_contract import _ready
from test_scoped_proof import _fake_uv, _stub
from test_stage_bindings import _point, _run_record, _write_points

from eii_custodian.publicdata.places import PlacesError
from eii_custodian.publicdata.places.build import _verifications
from eii_custodian.publicdata.places.display import PubPlace

_PLACES = Path(
    os.environ.get(
        "PROOF_DATE_PACKAGE",
        str(ROOT / "custodian/src/eii_custodian/publicdata/places"),
    )
)


def _stage(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capture: dict[str, object]
) -> tuple[object, int]:
    mod = load_module(slot.module, "stage_date_call")

    def fake_frame(*_args: object, **kwargs: object) -> object:
        if kwargs.get("output") is not None:
            raise AssertionError("frame_write")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {"municipalities": [city], "zones": [zone], "districts": (), "grid": ()},
        )()

    def fake_stage(config: object) -> object:
        capture["build_date"] = getattr(config, "build_date", None)
        return type("Outcome", (), {"complete": True})()

    monkeypatch.setattr(mod, "frame_grid", fake_frame)
    monkeypatch.setattr(mod, "run_places_stage", fake_stage)
    monkeypatch.setattr(mod, "_boundary", lambda items: items[0])
    monkeypatch.setattr(mod, "_tag", lambda _review: "ar")
    monkeypatch.setattr(
        mod, "_place_from_registry", lambda cache, _registry: (cache / "p", object())
    )
    monkeypatch.setattr(mod, "_buildings_from_registry", lambda _c, _r: ((), ()))
    monkeypatch.setattr(mod, "reviewed_selections", lambda _cache: {})
    monkeypatch.setattr(mod, "load_registry", lambda: ())
    monkeypatch.setattr(mod, "repository_root", lambda: slot.mini)
    try:
        code = mod.main(["places_stage_call.py", str(slot.copy)])
    finally:
        mod.remove_network_guard()
    return mod, code


def test_derived_date_reaches_the_stage_and_refuses_a_later_check(
    slot: Slot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run-record date is passed, and a later check is bad_check_date."""
    _run_record(slot.copy / "build-run.json")
    capture: dict[str, object] = {}
    _stage(slot, monkeypatch, capture)
    derived = capture.get("build_date")
    assert isinstance(derived, date)
    later = date.fromordinal(derived.toordinal() + 1).isoformat()
    same = derived.isoformat()
    folder = slot.root / "verified"
    folder.mkdir()
    header = (
        "place_id,check_date,reviewer_role,verification_link,status,"
        "verification_source\n"
    )
    row = "p1,{day},role,https://example.invalid/v,verified_open,official_website\n"
    early = folder / "early.csv"
    late = folder / "late.csv"
    early.write_text(header + row.format(day=same), encoding="utf-8")
    late.write_text(header + row.format(day=later), encoding="utf-8")
    place = PubPlace(
        "p1",
        "invented",
        None,
        "shop",
        "other",
        Decimal("51"),
        Decimal("25"),
        1,
        "rel",
        "src",
        "invented",
        Decimal("0.7000"),
        "",
    )
    _verifications((), early, None, (place,), derived)
    with pytest.raises(PlacesError) as caught:
        _verifications((), late, None, (place,), derived)
    assert caught.value.reason == "bad_check_date"


def test_missing_run_record_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A cache without build-run.json is run_record_missing."""
    record = slot.copy / "build-run.json"
    if record.exists():
        record.unlink()
    capture: dict[str, object] = {}
    _mod, code = _stage(slot, monkeypatch, capture)
    assert code == 1
    assert capsys.readouterr().out.strip() == "run_record_missing"


def test_run_record_without_the_field_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A run record without started_utc is run_record_field."""
    (slot.copy / "build-run.json").write_text("{}\n", encoding="utf-8")
    _mod, code = _stage(slot, monkeypatch, {})
    assert code == 1
    assert capsys.readouterr().out.strip() == "run_record_field"


def test_unparsed_run_record_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A started_utc value that does not parse is run_record_unparsed."""
    (slot.copy / "build-run.json").write_text(
        '{"started_utc":"not-a-stamp"}\n', encoding="utf-8"
    )
    _mod, code = _stage(slot, monkeypatch, {})
    assert code == 1
    assert capsys.readouterr().out.strip() == "run_record_unparsed"


def test_cache_root_link_is_refused_before_stage(slot: Slot) -> None:
    """A symlink cache root is refused before the stage runs."""
    linked = slot.root / "linked-copy"
    linked.symlink_to(slot.copy, target_is_directory=True)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", copy=linked)
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


def test_ancestor_link_is_refused_before_stage(slot: Slot) -> None:
    """A symlink above the cache is refused before the stage runs."""
    import shutil

    real_parent = slot.root / "real-parent"
    real_parent.mkdir()
    shutil.copytree(slot.copy, real_parent / "cache")
    link_parent = slot.root / "link-parent"
    link_parent.symlink_to(real_parent, target_is_directory=True)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", copy=link_parent / "cache")
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


@pytest.mark.parametrize("cache", ["copy", "reference"])
@pytest.mark.parametrize("ancestor", [False, True])
@pytest.mark.parametrize("suffix", ["/", "//", "/./"])
def test_raw_link_spellings_are_refused(
    slot: Slot, cache: str, ancestor: bool, suffix: str
) -> None:
    """Both raw arguments are inspected before trailing separators disappear."""
    linked = slot.root / "linked"
    target = getattr(slot, cache)
    linked.symlink_to(target.parent if ancestor else target, target_is_directory=True)
    raw = str(linked) + ("/" + target.name if ancestor else "") + suffix
    digest = _stub(slot.module, "print('PASS')\n")
    args = [
        "bash",
        str(slot.shell),
        str(slot.copy),
        str(slot.reference),
        digest,
        str(slot.root / "out"),
    ]
    args[2 if cache == "copy" else 3] = raw
    result = run(args)
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


def test_omitted_offline_is_absent_before_the_wrapper(
    slot: Slot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller that drops UV_OFFLINE does not pass it into the wrapper."""
    monkeypatch.setenv("UV_OFFLINE", "1")
    captured: list[dict[str, str]] = []
    original = subprocess.run

    def wrapped(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        script = any(str(part).endswith("scoped_replay.sh") for part in args)
        if args and Path(str(args[0])).name == "bash" and script:
            env = kwargs.get("env")
            if isinstance(env, dict):
                captured.append(env)
        return original(args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(subprocess, "run", wrapped)
    env = _fake_uv(slot.root / "bin")
    env.pop("UV_OFFLINE", None)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert captured
    assert "UV_OFFLINE" not in captured[0]
    assert result.returncode == 0


def test_socket_entry_points_hit_the_guard(slot: Slot) -> None:
    """connect, connect_ex and create_connection hit the installed guard."""
    mod = load_module(slot.module, "stage_sockets")

    class _Sentinel(socket.socket):
        def connect(self, *_args: object, **_kwargs: object) -> None:
            raise OSError("sentinel_blocked")

        def connect_ex(self, *_args: object, **_kwargs: object) -> int:
            raise OSError("sentinel_blocked")

    def _sentinel_create(*_args: object, **_kwargs: object) -> object:
        raise OSError("sentinel_blocked")

    original_socket = socket.socket
    original_create = socket.create_connection
    socket.socket = _Sentinel  # type: ignore[misc]
    socket.create_connection = _sentinel_create  # type: ignore[assignment]
    try:
        mod.install_network_guard()
        try:
            held = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            with pytest.raises(OSError, match=r"^network_attempt$"):
                held.connect(("203.0.113.5", 9))
            with pytest.raises(OSError, match=r"^network_attempt$"):
                held.connect_ex(("203.0.113.5", 9))
            with pytest.raises(OSError, match=r"^network_attempt$"):
                socket.create_connection(("203.0.113.5", 9))
        finally:
            mod.remove_network_guard()
    finally:
        socket.socket = original_socket  # type: ignore[misc]
        socket.create_connection = original_create


def test_receipt_write_failure_is_closed(slot: Slot) -> None:
    """A destination that cannot be written is write_failed."""
    inputs = slot.root / "inputs.json"
    inputs.write_text("{}\n", encoding="utf-8")
    blocked = slot.root / "blocked"
    blocked.mkdir()
    blocked.chmod(0)
    dest = blocked / "receipt.json"
    try:
        result = subprocess.run(
            [
                "uv",
                "run",
                "--offline",
                "--locked",
                "python",
                str(slot.check),
                "--write-receipt",
                str(dest),
                str(inputs),
                "h",
                "t",
                module_sha(slot),
                "0",
                "PASS",
                "a",
                "b",
                "c",
                "d",
                "e",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        blocked.chmod(0o700)
    assert result.returncode == 2
    assert reason(result) == "write_failed"
    assert "Traceback" not in result.stderr


def test_invalid_point_encoding_is_parse_failed(slot: Slot) -> None:
    """Output bytes that are not text are parse_failed."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    (slot.copy / name).write_bytes(b"\xff")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 2
    assert reason(result) == "parse_failed"
    assert "Traceback" not in result.stderr


# (module, function, callee, argument) names the reviewed forwarding edges.
_DATE_EDGES = frozenset(
    {
        ("integrate.py", "frame_when_ready", "build_public_frame", "build_date"),
        ("integrate.py", "run_places_before_gazetteer", "StageConfig", "build_date"),
        ("stage.py", "run_places_stage", "build_places", "build_date"),
        ("build.py", "build_places", "_verifications", "4"),
        ("build.py", "_verifications", "accept_verification", "2"),
        ("build.py", "_verifications", "load_verified_places", "3"),
        ("review.py", "load_verified_places", "_verification", "2"),
        ("review.py", "accept_verification", "_checked", "7"),
        ("review.py", "_verification", "_checked", "7"),
    }
)


def _value_uses(path: Path) -> list[str]:
    """Reject an unknown edge or an extra occurrence of an approved edge."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    seen: dict[tuple[str, ...], int] = {}
    found: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Name, ast.Attribute)) or not isinstance(
            node.ctx, ast.Load
        ):
            continue
        if not (
            (isinstance(node, ast.Name) and node.id == "build_date")
            or (isinstance(node, ast.Attribute) and node.attr == "build_date")
        ):
            continue
        owner = parents.get(node)
        while owner is not None and not isinstance(
            owner, (ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            owner = parents.get(owner)
        function = owner.name if owner is not None else ""
        parent = parents.get(node)
        signature = _date_edge(path.name, function, parent, node, parents)
        limit = 1
        if _allowed_compare(path.name, function, parent, node):
            signature = (path.name, function, ast.unparse(parent))
            limit = 2 if path.name == "build.py" else 1
        if signature is not None:
            seen[signature] = seen.get(signature, 0) + 1
        if signature is None or seen[signature] > limit:
            found.append(f"{path.name}:{node.lineno}")
    return found


def _date_edge(filename, function, parent, node, parents):
    if isinstance(parent, ast.keyword):
        call = parents.get(parent)
        slot = parent.arg
    elif isinstance(parent, ast.Call) and node in parent.args:
        call = parent
        slot = str(parent.args.index(node))
    else:
        return None
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return None
    signature = (filename, function, call.func.id, slot)
    expected = "config.build_date" if filename == "stage.py" else "build_date"
    if signature in _DATE_EDGES and ast.unparse(node) == expected:
        return signature
    return None


def _allowed_compare(filename, function, parent, node) -> bool:
    if not isinstance(node, ast.Name) or not isinstance(parent, ast.Compare):
        return False
    shape = ast.unparse(parent)
    return (
        filename == "build.py"
        and function == "_verifications"
        and shape == "build_date is None"
    ) or (
        filename == "review.py"
        and function == "_checked"
        and shape == "parsed > build_date"
    )


def test_build_date_value_uses_stay_inside_the_two_sites() -> None:
    """A new value use of build_date in the places package fails this test."""
    found: list[str] = []
    for path in sorted(_PLACES.glob("*.py")):
        found.extend(_value_uses(path))
    assert found == []


@pytest.mark.parametrize(
    ("filename", "body"),
    [
        ("build.py", "def build_places(build_date):\n    print(build_date)\n"),
        (
            "review.py",
            "def _checked(build_date, parsed):\n"
            "    if parsed > build_date: pass\n"
            "    if parsed > build_date: pass\n",
        ),
        ("extra.py", "def extra(build_date):\n    consume(value=build_date)\n"),
    ],
)
def test_additional_date_consumers_are_rejected(
    tmp_path: Path, filename: str, body: str
) -> None:
    """A call, a duplicate approved comparison and another module are uses."""
    path = tmp_path / filename
    path.write_text(body, encoding="utf-8")
    assert _value_uses(path), "additional build_date use escaped the guard"


def test_receipt_round_trip_keeps_the_slot(slot: Slot) -> None:
    """The imported receipt helper still builds a receipt for this slot."""
    path, _parent, _module = write_receipt(slot, module_sha(slot))
    assert path.is_file()
