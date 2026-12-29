"""The serving process sets the interpreter turn once, just before the server."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVE = ROOT / "scripts/operations/serve.py"
TURN = 0.001
WALK_ROOTS = ("core/src", "custodian/src", "product/src", "scripts")

CHILD = r"""
import gc
import importlib.util
import sys
import types
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(sys.argv[1])
SERVE = ROOT / "scripts/operations/serve.py"


def _pkg(name):
    module = sys.modules.get(name)
    if module is None:
        module = types.ModuleType(name)
        module.__path__ = []
        sys.modules[name] = module
    return module


def _mod(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    parent, _, child = name.rpartition(".")
    if parent:
        setattr(_pkg(parent), child, module)
    return module


class _Store:
    release_id = "ab" * 32

    def close(self):
        return None


class _Ledger:
    def row_count(self):
        return 0

    def close(self):
        return None


@contextmanager
def _limit(_connection):
    yield


spec = importlib.util.spec_from_file_location("serve_under_test", SERVE)
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
recorded = {}


def run(app, **_options):
    recorded["interval"] = sys.getswitchinterval()


uvicorn = types.ModuleType("uvicorn")
uvicorn.run = run
sys.modules["uvicorn"] = uvicorn
env = SimpleNamespace(name="development", home=ROOT, state=ROOT, release=ROOT)
request = {
    "release_id": "ab" * 32,
    "application_sha256": "cd" * 32,
    "backend_port": 9,
}
_pkg("eii_product")
_pkg("eii_product.api")
_pkg("eii_product.store")
_pkg("eii_product.ledger")
_pkg("operations")
_mod("eii_product.api.app", create_app=lambda *a, **k: object())
_mod("eii_product.api.area_context", routing_from_release=lambda *_: None)
_mod(
    "eii_product.api.health",
    HealthSource=lambda *a, **k: object(),
    local_assets=lambda *a, **k: ("ok", "ok", "ok"),
)
_mod(
    "eii_product.api.map_assets",
    map_asset_paths=lambda *_: SimpleNamespace(
        tile_dir=ROOT, font_dir=ROOT, basemap_name=None
    ),
)
_mod("eii_product.api.startup", ServingPolicy=lambda *a, **k: object())
_mod("eii_product.config", read_esri_api_key=lambda: None)
_mod("eii_product.kept", serve_for_life=lambda: None, settle=lambda: None)
_mod("eii_product.ledger.local", LocalLedger=lambda *_: _Ledger())
_mod("eii_product.store.embedded", EmbeddedStore=lambda *a, **k: _Store())
_mod("eii_product.store.postgres", PostgresStore=lambda *a, **k: _Store())
_mod("eii_product.store.registry", PACKAGED=object())
_mod(
    "eii_product.store.startup",
    postgres_snapshot=lambda *a, **k: None,
    verify_startup=lambda *a, **k: object(),
)
_mod("operations.activation", entries=lambda *_: [{"request": request}])
_mod("operations.common", Refusal=RuntimeError)
_mod(
    "operations.config",
    fc_setting_reader=lambda *_: (lambda: None),
    persistent_paths=lambda *_: (ROOT / "ledger.sqlite", ROOT / "count"),
)
_mod(
    "operations.deploy",
    request_for=lambda *a, **k: request,
    staging_probe=lambda *a, **k: None,
)
_mod(
    "operations.evidence",
    exposure=lambda *a, **k: None,
    verify_evidence=lambda *a, **k: {},
)
_mod(
    "operations.runtime",
    app_connection=lambda *_: SimpleNamespace(close=lambda: None, closed=False),
    building_limit=_limit,
    installed=lambda *a, **k: (ROOT, {"features": {}}),
)
serve.verify_runtime = lambda: None
serve._environment = lambda: (env, {})
serve._start_reason = lambda *a, **k: None
sys.argv = [
    "serve.py",
    "--release-id",
    request["release_id"],
    "--application-sha256",
    request["application_sha256"],
    "--port",
    "9",
]
code = serve.main()
print(code)
print(recorded["interval"])
"""


def test_the_start_file_hands_over_with_the_short_turn():
    """T7: the turn is 0.001 at the hand-over; this process keeps its own."""
    before = sys.getswitchinterval()
    child = subprocess.run(
        [sys.executable, "-P", "-c", CHILD, str(ROOT)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    after = sys.getswitchinterval()
    assert after == before
    assert child.returncode == 0, child.stdout + child.stderr
    lines = [line for line in child.stdout.splitlines() if line]
    assert lines[0] == "0"
    assert float(lines[1]) == TURN


def _tracked_python() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", *WALK_ROOTS],
        check=True,
        capture_output=True,
        cwd=ROOT,
    )
    found = []
    for raw in listed.stdout.split(b"\0"):
        if not raw:
            continue
        path = ROOT / raw.decode()
        if path.suffix != ".py":
            continue
        if "scripts/tests/" in path.as_posix():
            continue
        found.append(path)
    return found


def setters_in(source: str, filename: str) -> list[str]:
    """Find a setswitchinterval call, import, or assignment to another name."""
    tree = ast.parse(source, filename=filename)
    hits: list[str] = []
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "sys":
            for alias in node.names:
                if alias.name == "setswitchinterval":
                    imported.add(alias.asname or alias.name)
                    hits.append(filename + ":import")
        if isinstance(node, ast.Assign):
            value = node.value
            named = (
                isinstance(value, ast.Name)
                and value.id in imported | {"setswitchinterval"}
            ) or (
                isinstance(value, ast.Attribute) and value.attr == "setswitchinterval"
            )
            if named:
                hits.append(filename + ":assign")
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in imported | {
                "setswitchinterval"
            }:
                hits.append(filename + ":call")
            if isinstance(func, ast.Attribute) and func.attr == "setswitchinterval":
                hits.append(filename + ":call")
    return hits


def test_the_finder_sees_an_invented_import_and_an_assignment():
    """T8 plant texts: the finder reports both invented forms."""
    imported = setters_in("from sys import setswitchinterval\n", "invented_import.py")
    assigned = setters_in(
        "import sys\nswitch = sys.setswitchinterval\n", "invented_assign.py"
    )
    assert imported == ["invented_import.py:import"]
    assert assigned == ["invented_assign.py:assign"]


def test_only_the_start_file_sets_the_turn():
    """T8: no other walked file sets the interpreter turn."""
    hits = []
    for path in _tracked_python():
        relative = path.relative_to(ROOT).as_posix()
        hits.extend(setters_in(path.read_text(encoding="utf-8"), relative))
    allowed = [hit for hit in hits if hit.startswith("scripts/operations/serve.py:")]
    others = [hit for hit in hits if not hit.startswith("scripts/operations/serve.py:")]
    assert others == []
    assert allowed == ["scripts/operations/serve.py:call"]
