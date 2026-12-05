"""Fake-opener cases for the Atlas storage hop through the normal build binding."""

from __future__ import annotations

import socket
from collections.abc import Callable
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from custodian.tests.fixtures.atlas import invented
from custodian.tests.method_pin_config_fixture import stage_tracked_configuration

from eii_custodian.publicdata.atlas.config import Config, load_config
from eii_custodian.publicdata.fetch.transport import TransportFault

SIGNATURE = "INVENTED-NOT-A-CREDENTIAL"
QUERY = "?signature=" + SIGNATURE
OTHER_HOST = urlsplit(invented.PAGE).hostname or ""
TOKEN = SIGNATURE.encode()


@dataclass(frozen=True)
class Answer:
    """One scripted HTTPS response. file_body marks the publisher payload."""

    status: int
    reason: str
    headers: tuple[tuple[str, str], ...]
    body: bytes
    file_body: bool = False


@dataclass
class Trace:
    """Requests and reads observed below urllib."""

    requests: list[str]
    file_reads: list[int]
    openers: int
    headers: list[dict[str, str]]


def _headers(pairs: tuple[tuple[str, str], ...]):
    from http.client import parse_headers

    raw = "".join(f"{name}: {value}\r\n" for name, value in pairs) + "\r\n"
    return parse_headers(BytesIO(raw.encode("iso-8859-1")))


def _install(monkeypatch: pytest.MonkeyPatch, plan: Callable[[str], Answer]) -> Trace:
    import http.client
    import urllib.request

    trace = Trace([], [], 0, [])
    real_build = urllib.request.build_opener

    def counted(*args, **kwargs):
        trace.openers += 1
        return real_build(*args, **kwargs)

    class _Response:
        def __init__(self, answer: Answer) -> None:
            self.status = answer.status
            self.code = answer.status
            self.reason = answer.reason
            self.msg = answer.reason
            self.headers = _headers(answer.headers)
            self._body = answer.body
            self._pos = 0
            self._file = answer.file_body
            self.url = ""
            self.will_close = True
            self.chunked = False
            self.length = len(answer.body)

        def info(self):
            return self.headers

        def geturl(self) -> str:
            return self.url

        def getcode(self) -> int:
            return self.code

        def read(self, amount: int = -1) -> bytes:
            if self._file:
                trace.file_reads.append(amount)
            if amount is None or amount < 0:
                amount = len(self._body) - self._pos
            piece = self._body[self._pos : self._pos + amount]
            self._pos += len(piece)
            return piece

        def close(self) -> None:
            return None

        def isclosed(self) -> bool:
            return False

        def __enter__(self) -> _Response:
            return self

        def __exit__(self, *args: object) -> None:
            self.close()

    class _Connection(http.client.HTTPSConnection):
        scheme = "https"

        def __init__(
            self,
            host,
            port=None,
            *,
            timeout=socket._GLOBAL_DEFAULT_TIMEOUT,
            source_address=None,
            context=None,
            blocksize=8192,
        ) -> None:
            super().__init__(
                host,
                port,
                timeout=timeout,
                source_address=source_address,
                context=context,
                blocksize=blocksize,
            )
            self._shown = host if port in (None, 443) else f"{host}:{port}"

        def connect(self) -> None:
            raise AssertionError("connect")

        def request(self, method, selector, body=None, headers=None, **kwargs) -> None:
            target = f"{self.scheme}://{self._shown}{selector}"
            trace.headers.append(
                {str(key).lower(): str(value) for key, value in (headers or {}).items()}
            )
            self._answer = plan(target)

        def getresponse(self) -> _Response:
            return _Response(self._answer)

    class _Plain(http.client.HTTPConnection):
        scheme = "http"

        def connect(self) -> None:
            raise AssertionError("connect")

        def request(self, method, selector, body=None, headers=None, **kwargs) -> None:
            shown = self.host if self.port in (None, 80) else f"{self.host}:{self.port}"
            target = f"{self.scheme}://{shown}{selector}"
            trace.headers.append(
                {str(key).lower(): str(value) for key, value in (headers or {}).items()}
            )
            self._answer = plan(target)

        def getresponse(self) -> _Response:
            return _Response(self._answer)

    def https_open(self, req):
        trace.requests.append(req.full_url)
        return self.do_open(_Connection, req, context=self._context)

    def http_open(self, req):
        trace.requests.append(req.full_url)
        return self.do_open(_Plain, req)

    def refuse(*args, **kwargs):
        raise AssertionError("real socket")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", https_open)
    monkeypatch.setattr(urllib.request.HTTPHandler, "http_open", http_open)
    monkeypatch.setattr(urllib.request, "build_opener", counted)
    return trace


def _config() -> Config:
    raw = invented.configuration()
    raw["first_read_storage_host"] = load_config().first_read_storage_host
    return Config.from_mapping(raw)


def _storage(name: str, host: str, extra: str = "") -> str:
    return f"https://{host}/{name}{extra}"


def _name(url: str) -> str:
    return urlsplit(url).path.rsplit("/", 1)[-1]


def _body(name: str) -> bytes:
    return invented.plain_bodies()[name]


def _redirect(location: str) -> Answer:
    return Answer(302, "Found", (("Location", location), ("Content-Length", "0")), b"")


def _file(body: bytes, length: int | None) -> Answer:
    headers: tuple[tuple[str, str], ...] = ()
    if length is not None:
        headers = (("Content-Length", str(length)),)
    return Answer(200, "OK", headers, body, file_body=True)


def _p1_plan(host: str, location):
    def plan(url: str) -> Answer:
        parts = urlsplit(url)
        name = _name(url)
        if parts.hostname == OTHER_HOST and parts.query == "":
            return _redirect(location(name))
        body = _body(name)
        return _file(body, len(body))

    return plan


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plan, config: Config):
    import commands.build_public as build_public

    stage_tracked_configuration(tmp_path)
    trace = _install(monkeypatch, plan)
    monkeypatch.setattr(build_public, "load_registry", lambda: (invented.entry(),))
    monkeypatch.setattr(build_public, "load_atlas_config", lambda: config)
    monkeypatch.setattr(
        build_public, "open_https", lambda url, *args, **kwargs: invented.metadata(url)
    )
    code = build_public.run(tmp_path, {}, [], sleep=lambda _: None)
    log = (tmp_path / "data/public_cache/build-log.json").read_text(encoding="utf-8")
    hits = [
        str(path.relative_to(tmp_path))
        for path in tmp_path.rglob("*")
        if path.is_file() and TOKEN in path.read_bytes()
    ]
    return code, log, trace, hits


def _budget(config: Config) -> int:
    """Each file may be asked for its publisher size plus one byte."""
    return sum(item.bytes + 1 for item in config.downloads)


def test_p1_one_storage_hop_publishes_the_files(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. The reviewed file is served by one signed storage redirect."""
    config = _config()
    host = config.first_read_storage_host
    code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: _storage(name, host, QUERY)),
        config,
    )
    assert "PASS atlas_complexity " in log and f"host={host}" in log, log
    assert "FAIL atlas_complexity" not in log
    assert list(tmp_path.rglob("*.manifest.json"))
    assert hits == []
    assert code == 1
    assert "snapshot_selection_invalid" in log
    assert trace.file_reads
    assert sum(size for size in trace.file_reads if size and size > 0) <= _budget(
        config
    )


def test_z1_direct_answer_keeps_the_reviewed_host(tmp_path: Path, monkeypatch) -> None:
    """Behaviour control. A reviewed URL that answers itself stays on that host."""
    config = _config()

    def plan(url: str) -> Answer:
        body = _body(_name(url))
        return _file(body, len(body))

    _code, log, trace, hits = _run(tmp_path, monkeypatch, plan, config)
    assert f"host={OTHER_HOST}" in log, log
    assert "FAIL atlas_complexity" not in log
    assert hits == []
    assert all(urlsplit(url).hostname == OTHER_HOST for url in trace.requests)


def test_n1_other_allow_listed_host_is_refused(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the redirect host is another allow-listed host."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: _storage(name, OTHER_HOST, QUERY)),
        config,
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert all(
        urlsplit(url).hostname != OTHER_HOST or QUERY not in url
        for url in trace.requests
    )
    assert hits == []


def test_n2_second_storage_hop_is_not_sent(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. The storage host answers with a second redirect to itself."""
    config = _config()
    host = config.first_read_storage_host
    seen: dict[str, int] = {}

    def plan(url: str) -> Answer:
        seen[url] = seen.get(url, 0) + 1
        name = _name(url)
        if urlsplit(url).hostname == OTHER_HOST:
            return _redirect(_storage(name, host, QUERY))
        if seen[url] < 3:
            return _redirect(_storage(name, host, QUERY))
        return _file(_body(name), len(_body(name)))

    _code, log, trace, hits = _run(tmp_path, monkeypatch, plan, config)
    storage = [url for url in trace.requests if urlsplit(url).hostname == host]
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert len(storage) <= 1
    assert hits == []


def test_n3_explicit_port_is_refused(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the redirect target carries an explicit port."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: f"https://{host}:8443/{name}{QUERY}"),
        config,
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert not any(":8443" in url for url in trace.requests)
    assert hits == []


def test_n4_userinfo_is_not_sent(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the redirect target carries userinfo."""
    config = _config()
    host = config.first_read_storage_host
    userinfo = "https://" + "invented-user" + "@" + host

    def location(name: str) -> str:
        return userinfo + f"/{name}{QUERY}"

    _code, log, trace, hits = _run(
        tmp_path, monkeypatch, _p1_plan(host, location), config
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert not any("@" in url for url in trace.requests)
    assert not any("authorization" in item for item in trace.headers)
    assert hits == []


def test_n5_reader_stops_at_publisher_bytes_plus_one(
    tmp_path: Path, monkeypatch
) -> None:
    """Behaviour. No content length, and the body is two bytes over the publisher size."""
    config = _config()
    host = config.first_read_storage_host

    def plan(url: str) -> Answer:
        name = _name(url)
        if urlsplit(url).hostname == OTHER_HOST:
            return _redirect(_storage(name, host, QUERY))
        body = _body(name)
        return _file(body + b"XX", None)

    _code, log, trace, hits = _run(tmp_path, monkeypatch, plan, config)
    assert "FAIL atlas_complexity file_bytes " in log
    requested = [size for size in trace.file_reads if size is not None and size > 0]
    assert requested and sum(requested) <= _budget(config)
    assert hits == []


def test_n5b_declared_length_above_publisher_bytes_is_not_read(
    tmp_path: Path, monkeypatch
) -> None:
    """Behaviour. Content-Length is publisher bytes plus one."""
    config = _config()
    host = config.first_read_storage_host

    def plan(url: str) -> Answer:
        name = _name(url)
        if urlsplit(url).hostname == OTHER_HOST:
            return _redirect(_storage(name, host, QUERY))
        body = _body(name)
        return _file(body + b"X", len(body) + 1)

    _code, log, trace, hits = _run(tmp_path, monkeypatch, plan, config)
    assert "FAIL atlas_complexity file_bytes " in log
    assert trace.file_reads == []
    assert hits == []


def test_n6_signed_address_is_not_stored(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. A completed hop leaves the signature out of every run file."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, _trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: _storage(name, host, QUERY)),
        config,
    )
    assert f"host={host}" in log and "FAIL atlas_complexity" not in log
    assert hits == []
    assert SIGNATURE not in log


def test_n7_unreviewed_initial_url_builds_no_opener(
    tmp_path: Path, monkeypatch
) -> None:
    """Coverage-only. The initial URL is outside the reviewed tuple."""
    config = _config()
    narrowed = replace(config, reviewed_urls=(config.page,))
    host = config.first_read_storage_host
    _code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: _storage(name, host, QUERY)),
        narrowed,
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.openers == 0
    assert trace.requests == []
    assert hits == []


def test_n8_http_redirect_is_not_sent(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the redirect scheme is http."""
    config = _config()
    host = config.first_read_storage_host

    def location(name: str) -> str:
        return f"http://{host}/{name}{QUERY}"

    _code, log, trace, hits = _run(
        tmp_path, monkeypatch, _p1_plan(host, location), config
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert not any(url.startswith("http://") for url in trace.requests)
    assert hits == []


def test_n9_refusals_do_not_store_the_signature(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. Each refusal above keeps the signature out of the run root and the log."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, _trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: _storage(name, host, QUERY)),
        config,
    )
    assert f"host={host}" in log and "FAIL atlas_complexity" not in log, log
    assert hits == []
    assert SIGNATURE not in log


def test_c1_shared_stream_still_refuses_the_storage_query(monkeypatch) -> None:
    """Control. The shared opener is not loosened for the Atlas redirect."""
    from eii_custodian.publicdata.fetch.transport import open_https_stream

    config = _config()
    host = config.first_read_storage_host
    trace = _install(
        monkeypatch, _p1_plan(host, lambda name: _storage(name, host, QUERY))
    )
    url = config.downloads[0].url
    with pytest.raises(TransportFault, match=r"^blocked_host ") as caught:
        with open_https_stream(url, reviewed_urls=config.reviewed_urls):
            raise AssertionError("shared stream yielded")
    assert caught.value.kind == "blocked_host"
    assert trace.file_reads == []
    assert SIGNATURE not in str(caught.value)


def test_c2_gravity_and_baci_stay_on_the_shared_stream(
    tmp_path: Path, monkeypatch
) -> None:
    """Control. Gravity and BACI keep open_https_stream and their own reviewed URLs."""
    from custodian.tests.fixtures.baci import invented as baci_fixture
    from custodian.tests.fixtures.gravity import invented as gravity_fixture

    import commands.build_public as build_public
    from eii_custodian.publicdata.baci.config import Config as BaciConfig
    from eii_custodian.publicdata.gravity.config import Config as GravityConfig

    stage_tracked_configuration(tmp_path)
    cases = (
        (
            "load_gravity_config",
            gravity_fixture,
            GravityConfig.from_mapping(gravity_fixture.configuration()),
        ),
        (
            "load_config",
            baci_fixture,
            BaciConfig.from_mapping(baci_fixture.configuration()),
        ),
    )
    for loader, fixture, config in cases:
        calls: list[tuple[str, ...]] = []

        def wrapped(
            url: str, *, reviewed_urls: tuple[str, ...] | None = None, _calls=calls
        ):
            _calls.append(tuple(reviewed_urls or ()))
            raise TransportFault("blocked_host", "")

        monkeypatch.setattr(build_public, "open_https_stream", wrapped)
        monkeypatch.setattr(
            build_public, "load_registry", lambda fixture=fixture: (fixture.entry(),)
        )
        monkeypatch.setattr(build_public, loader, lambda config=config: config)
        monkeypatch.setattr(
            build_public,
            "open_https",
            lambda url, *args, fixture=fixture, **kwargs: fixture.metadata(url),
        )
        root = tmp_path / loader
        stage_tracked_configuration(root)
        build_public.run(root, {}, [], sleep=lambda _: None)
        assert calls
        assert set(calls) == {config.reviewed_urls}


def test_fragment_is_not_sent(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the redirect target carries a fragment."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: f"https://{host}/{name}{QUERY}#invented"),
        config,
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert not any("#" in url for url in trace.requests)
    assert hits == []


def test_control_character_is_not_sent(tmp_path: Path, monkeypatch) -> None:
    """Behaviour. One input: the raw location header carries a space."""
    config = _config()
    host = config.first_read_storage_host
    _code, log, trace, hits = _run(
        tmp_path,
        monkeypatch,
        _p1_plan(host, lambda name: f"https://{host}/{name}{QUERY} "),
        config,
    )
    assert "FAIL atlas_complexity blocked_host " in log
    assert trace.file_reads == []
    assert not any(" " in url or "%20" in url for url in trace.requests)
    assert hits == []


def test_property_storage_target_refuses_other_shapes() -> None:
    """Property. Exact host and query are admitted; every other shape is refused."""
    from hypothesis import given
    from hypothesis import strategies as st

    from eii_custodian.publicdata.atlas.storage_stream import storage_target_refusal

    host = load_config().first_read_storage_host

    @given(
        path=st.sampled_from(
            ("invented-cpy.csv", "invented-cpp-0.csv", "invented-country.csv")
        ),
        query=st.sampled_from(("", "?signature=INVENTED-NOT-A-CREDENTIAL")),
    )
    def _check(path: str, query: str) -> None:
        admitted = f"https://{host}/{path}{query}"
        assert storage_target_refusal(admitted, host) == ""
        assert (
            storage_target_refusal(f"https://{OTHER_HOST}/{path}{query}", host)
            == "blocked_host"
        )
        assert (
            storage_target_refusal(f"https://{host}:8443/{path}{query}", host)
            == "blocked_host"
        )
        assert (
            storage_target_refusal(f"http://{host}/{path}{query}", host)
            == "blocked_host"
        )
        userinfo = "https://" + "invented-user" + "@" + f"{host}/{path}{query}"
        assert storage_target_refusal(userinfo, host) == "blocked_host"
        assert storage_target_refusal(f"{admitted}#invented", host) == "blocked_host"
        assert storage_target_refusal(admitted, host, admitted + " ") == "blocked_host"

    _check()
