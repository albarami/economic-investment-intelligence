"""Decision 0152 option A: invented identities and one-input refusal cases."""

import json
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from hashlib import md5, sha256
from types import SimpleNamespace

import pytest
from custodian.tests.fixtures.atlas.invented import (
    configuration,
    entry,
    metadata,
    plain_bodies,
    stream,
    write_files,
)
from custodian.tests.test_gravity_atlas_review import CLOCK, rewrite
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.atlas.config import AtlasError, Config, load_config
from eii_custodian.publicdata.atlas.contracts import read_selected
from eii_custodian.publicdata.atlas.fetch import _entry_check, fetch_atlas

# Lead counts of the verified held files, 2026-12-04 (decision 0152 option A item 3).
LEAD_COUNTED_ROWS = {
    "hs92_country_product_year_6.csv": 23_710_553,
    "hs92_country_country_product_year_6_1995_1999.csv": 46_685_840,
    "hs92_country_country_product_year_6_2000_2009.csv": 111_353_634,
    "hs92_country_country_product_year_6_2010_2019.csv": 134_001_826,
    "hs92_country_country_product_year_6_2020_2024.csv": 68_227_594,
    "location_country.csv": 233,
    "product_hs92.csv": 6_390,
}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("real opener forbidden")

    monkeypatch.setattr("urllib.request.build_opener", forbidden)


def loaded(raw=None):
    try:
        return Config.from_mapping(configuration() if raw is None else raw)
    except AtlasError as exc:
        pytest.fail(f"valid plain-file configuration refused: {exc}")


def acquire(cache, raw=None, transport=stream, source=None):
    return fetch_atlas(
        entry() if source is None else source,
        loaded(raw),
        metadata,
        transport,
        cache,
        lambda: CLOCK,
        lambda _: None,
    )


def counted():
    raw = configuration()
    raw["row_bound_origin"] = "lead_counted"
    for item in raw["downloads"]:
        item["rows_counted_on"] = "2091-01-01"
    return raw


def parse(tmp_path, config=None, bodies=None):
    import eii_custodian.publicdata.atlas.parse as parser

    assert hasattr(parser, "parse_files"), "plain CSV parser is required"
    if config is None:
        raw = configuration()
        if bodies is not None:
            for group in (raw["downloads"], raw["first_read_files"]):
                for item in group:
                    body = bodies[item["name"]]
                    item.update(
                        bytes=len(body),
                        md5=md5(body).hexdigest(),
                        observed_sha256=sha256(body).hexdigest(),
                    )
        config = loaded(raw)
    return parser.parse_files(write_files(tmp_path, bodies), config, tmp_path / "out")


def changed_transport(change):
    @contextmanager
    def transport(url):
        body = plain_bodies()[url.rsplit("/", 1)[-1]]
        body = change(body) if url == entry().url else body
        yield SimpleNamespace(
            final_url=url,
            hops=(),
            declared_length=None,
            chunks=iter([body]),
            content_type="text/csv",
        )

    return transport


def test_pending_downloads_copy_only_reviewed_identities():
    cfg = load_config()
    assert hasattr(cfg, "row_bound_origin"), "row and byte origins must be separate"
    assert cfg.byte_bound_origin == "source_evidence"
    assert cfg.row_bound_origin == "lead_counted"
    assert (
        cfg.confirmed is True
        and cfg.source_version == "18"
        and cfg.publisher_mapping == "pending"
    )
    first = {
        f.name: f
        for f in cfg.first_read_files
        if f.role in {"grain", "country_dictionary", "product_dictionary"}
    }
    assert {d.name for d in cfg.downloads} == set(first)
    assert len(cfg.downloads) == 7
    for d in cfg.downloads:
        f = first[d.name]
        assert (d.url, d.bytes, d.md5, d.observed_sha256) == (
            f.url,
            f.bytes,
            f.md5,
            f.observed_sha256,
        )
        assert (
            d.rows == (LEAD_COUNTED_ROWS[d.name],) * 2
            and d.rows_counted_on == "2026-12-04"
            and d.columns
            and d.header == f.observed_header
        )
    assert set(LEAD_COUNTED_ROWS) == set(first)


def test_plain_roundtrip_and_file_lineage(tmp_path):
    result = acquire(tmp_path)
    release = read_selected(tmp_path, result.digest)
    files = release.manifest["files"]
    assert set(files) == set(plain_bodies())
    assert "archives" not in release.manifest
    assert release.manifest["raw"] == 5 and release.manifest["selected"] == 3
    groups = [
        (release.country_product_year, "invented-cpy.csv"),
        (release.cpy_country, "invented-country.csv"),
        (release.cppy_country, "invented-country.csv"),
        (release.cpy_product, "invented-product.csv"),
        (release.cppy_product, "invented-product.csv"),
    ]
    for rows, name in groups:
        assert rows and {row.member_sha256 for row in rows} == {files[name]["sha256"]}
    assert {r.member_sha256 for r in release.country_partner_product_year} == {
        files[f"invented-cpp-{i}.csv"]["sha256"] for i in (0, 1)
    }
    for name, item in files.items():
        body = plain_bodies()[name]
        assert item["sha256"] == sha256(body).hexdigest()
        assert item["md5"] == md5(body).hexdigest() and item["bytes"] == len(body)
        side = json.loads(
            (
                tmp_path / "atlas_complexity" / (item["sha256"] + ".meta.json")
            ).read_text()
        )
        assert side["fetch_url"] == item["url"]
        assert side["sha256"] == item["sha256"] and side["fetch_host"] == item["host"]


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("byte_bound_origin", "lead_counted", "bounds_origin"),
        ("row_bound_origin", "source_evidence", "row_bound_origin"),
        ("byte_bound_origin", "unknown", "bounds_origin"),
        ("row_bound_origin", "unknown", "row_bound_origin"),
        ("byte_bound_origin", "pending", "bounds_unconfirmed"),
        ("row_bound_origin", "pending", "bounds_unconfirmed"),
    ],
)
def test_bound_origins(field, value, reason):
    raw = configuration()
    raw[field] = value
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("url", "https://www.data.gov.qa/other.csv"),
        ("bytes", 1),
        ("md5", "a" * 32),
        ("observed_sha256", "a" * 64),
        ("name", "other.csv"),
    ],
)
def test_first_read_identity(field, value):
    raw = configuration()
    raw["downloads"][0][field] = value
    with pytest.raises(AtlasError, match=r"^first_read_identity_mismatch$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("rows_counted_on", ""),
        ("rows_counted_on", "2091-02-30"),
        ("observed_sha256", ""),
        ("rows", [1, 2]),
    ],
)
def test_counted_bound_proof(field, value):
    raw = counted()
    raw["downloads"][0][field] = value
    with pytest.raises(AtlasError, match=r"^row_bound_origin$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("scope", ["grain", "total"])
def test_counted_sums(scope):
    raw = counted()
    if scope == "grain":
        raw["grain_rows"]["country_partner_product_year"] = [4, 4]
    else:
        raw["raw_rows"] = [6, 6]
    with pytest.raises(AtlasError, match=r"^row_sum$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("missing", "download_order"),
        ("extra", "download_order"),
        ("duplicate", "download_order"),
        ("url", "download_url"),
        ("kind", "finished_grain"),
        ("serves", "finished_grain"),
        ("dictionary", "dictionaries"),
    ],
)
def test_download_set(case, reason):
    raw = configuration()
    d = raw["downloads"]
    if case == "missing":
        d.pop(4)
    elif case == "extra":
        extra = deepcopy(d[4])
        extra["name"] = "extra.csv"
        d.append(extra)
    elif case == "duplicate":
        d.append(deepcopy(d[4]))
    elif case == "url":
        d[1]["url"] = d[0]["url"]
    elif case == "kind":
        raw["first_read_files"][4]["grain"] = "country_product_year"
    elif case == "serves":
        d[4]["grains"] = ["country_product_year"]
    else:
        d[5]["grains"] = ["country_product_year"]
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("md5", "A" * 32),
        ("md5", "a" * 31),
        ("observed_sha256", "A" * 64),
        ("observed_sha256", ""),
    ],
)
def test_file_checksums(field, value):
    raw = configuration()
    raw["downloads"][0][field] = value
    with pytest.raises(AtlasError, match=r"^file_checksum$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("field", ["columns", "header"])
def test_confirmed_mapping_required(field):
    raw = configuration()
    raw["downloads"][0][field] = {} if field == "columns" else []
    with pytest.raises(AtlasError, match=r"^member_schema$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("amount", [-1, 1])
def test_received_byte_count(tmp_path, amount):
    with pytest.raises(AtlasError, match=r"^file_bytes$"):
        acquire(
            tmp_path,
            transport=changed_transport(
                lambda body: body[:-1] if amount < 0 else body + b"x"
            ),
        )
    assert not list(tmp_path.rglob("*.manifest.json"))


def test_received_md5(tmp_path):
    with pytest.raises(AtlasError, match=r"^file_md5$"):
        acquire(
            tmp_path,
            transport=changed_transport(
                lambda body: body.replace(b"123456", b"123457", 1)
            ),
        )


def test_received_observed_hash(tmp_path):
    raw = configuration()
    raw["downloads"][0]["observed_sha256"] = "a" * 64
    raw["first_read_files"][0]["observed_sha256"] = "a" * 64
    with pytest.raises(AtlasError, match=r"^file_checksum$"):
        acquire(tmp_path, raw)


@pytest.mark.parametrize("signature", [b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"])
def test_zip_bytes_before_csv(tmp_path, signature):
    # Equal length, so media type/name cannot disguise the archive.
    raw = configuration()
    bodies = plain_bodies()
    body = signature + bodies["invented-cpy.csv"][4:]
    bodies["invented-cpy.csv"] = body
    for group in (raw["downloads"], raw["first_read_files"]):
        group[0]["md5"] = md5(body).hexdigest()
        group[0]["observed_sha256"] = sha256(body).hexdigest()
    with pytest.raises(AtlasError, match=r"^zip_for_csv$"):
        acquire(tmp_path, raw, changed_transport(lambda _: body))
    with pytest.raises(AtlasError, match=r"^zip_for_csv$"):
        parse(tmp_path, loaded(raw), bodies)


def test_pk_inside_body_is_plain(tmp_path):
    bodies = plain_bodies()
    bodies["invented-country.csv"] = bodies["invented-country.csv"].replace(
        b"Invented target", b"Invented PK target"
    )
    assert parse(tmp_path, bodies=bodies)["raw"] == 5


@pytest.mark.parametrize("field", ["row_count_min", "row_count_max"])
def test_registry_cannot_claim_lead_count(field):
    cfg = loaded(counted())
    row = replace(entry(), row_count_min=None, row_count_max=None)
    _entry_check(row, cfg)
    with pytest.raises(AtlasError, match=r"^registry_row_bound$"):
        _entry_check(replace(row, **{field: 5}), cfg)


def test_over_row(tmp_path):
    cfg = loaded()
    first, *rest = cfg.downloads
    cfg = replace(cfg, downloads=(replace(first, rows=(1, 1)), *rest))
    with pytest.raises(AtlasError, match=r"^trade_count$"):
        parse(tmp_path, cfg)


@pytest.mark.parametrize("scope", ["grain", "total"])
def test_raw_row_union(tmp_path, scope):
    cfg = loaded()
    cfg = replace(
        cfg,
        **(
            {"grain_rows": {**cfg.grain_rows, "country_partner_product_year": (4, 4)}}
            if scope == "grain"
            else {"raw_rows": (6, 6)}
        ),
    )
    with pytest.raises(AtlasError, match=r"^raw_count$"):
        parse(tmp_path, cfg)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("hash", "file_hash"),
        ("size", "file_bytes"),
        ("md5", "file_md5"),
        ("host", "source_chain"),
        ("url", "source_chain"),
        ("set", "file_hash"),
        ("configured_hash", "file_checksum"),
    ],
)
def test_selected_file_checks(tmp_path, case, reason):
    result = acquire(tmp_path)

    def tamper(manifest):
        item = manifest["files"]["invented-cpy.csv"]
        if case == "hash":
            item["sha256"] = "wrong"
        elif case == "size":
            item["bytes"] += 1
        elif case == "md5":
            item["md5"] = "a" * 32
        elif case == "host":
            item["host"] = "unreviewed.invalid"
        elif case == "url":
            item["url"] = "https://www.data.gov.qa/other.csv"
        elif case == "set":
            manifest["files"].pop("invented-cpp-3.csv")
        else:
            manifest["config"]["downloads"][0]["observed_sha256"] = "a" * 64
            manifest["config"]["first_read_files"][0]["observed_sha256"] = "a" * 64

    selected = rewrite(tmp_path, "atlas", result.digest, tamper)
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        read_selected(tmp_path, selected)


@settings(deadline=None)
@given(st.permutations(tuple(plain_bodies())))
def test_partition_order_preserves_union(order):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    raw = configuration()
    by_name = {d["name"]: d for d in raw["downloads"]}
    raw["downloads"] = [by_name[name] for name in order]
    with TemporaryDirectory() as folder:
        parsed = parse(Path(folder), loaded(raw))
        assert (
            parsed["raw"] == 5 and parsed["selected"] == 3 and parsed["excluded"] == 2
        )


def test_configured_storage_host_admission():
    raw = configuration()
    raw["first_read_storage_host"] = "unreviewed.invalid"
    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        Config.from_mapping(raw)


def test_selected_auxiliary_empty_host(tmp_path):
    result = acquire(tmp_path)
    selected = rewrite(
        tmp_path,
        "atlas",
        result.digest,
        lambda manifest: manifest["files"]["invented-cpp-0.csv"].update(host=""),
    )
    with pytest.raises(AtlasError, match=r"^source_chain$"):
        read_selected(tmp_path, selected)


def test_first_read_duplicate_parser_identity():
    raw = configuration()
    raw["first_read_files"].append(dict(raw["first_read_files"][0]))
    with pytest.raises(AtlasError, match=r"^download_order$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("field", ["rows_counted_on", "observed_sha256"])
def test_counted_proof_field_absent(field):
    raw = counted()
    del raw["downloads"][0][field]
    with pytest.raises(AtlasError, match=r"^row_bound_origin$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("amount", [-1, 1])
def test_verify_exact_bytes(tmp_path, amount):
    from eii_custodian.publicdata.atlas.parse import verify_file

    d = loaded().downloads[0]
    p = write_files(tmp_path)[d.name]
    with pytest.raises(AtlasError, match=r"^file_bytes$"):
        verify_file(p, replace(d, bytes=d.bytes + amount))


@pytest.mark.parametrize(
    "field,value,reason",
    [("md5", "a" * 32, "file_md5"), ("observed_sha256", "a" * 64, "file_checksum")],
)
def test_verify_checksum_guard(tmp_path, field, value, reason):
    from eii_custodian.publicdata.atlas.parse import verify_file

    d = loaded().downloads[0]
    p = write_files(tmp_path)[d.name]
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        verify_file(p, replace(d, **{field: value}))


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("bytes", 0, "configuration_count"),
        ("rows_counted_on", "2091-02-30", "row_bound_origin"),
    ],
)
def test_plain_metadata_edges(field, value, reason):
    raw = configuration()
    raw["downloads"][0][field] = value
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        Config.from_mapping(raw)


def test_parser_empty_measures(tmp_path):
    with pytest.raises(AtlasError, match=r"^measure_fields$"):
        parse(tmp_path, replace(loaded(), measures=()))


def test_parser_extra_file(tmp_path):
    from eii_custodian.publicdata.atlas.parse import parse_files

    file_paths = write_files(tmp_path)
    extra = tmp_path / "invented-extra.csv"
    extra.write_text("invented\n")
    file_paths[extra.name] = extra
    with pytest.raises(AtlasError, match=r"^finished_grain$"):
        parse_files(file_paths, loaded(), tmp_path / "out")


@pytest.mark.parametrize("body", [b"\xff\n", b'"unclosed\n'])
def test_plain_file_integrity(tmp_path, body):
    bodies = plain_bodies()
    # Keep a valid header so the malformed row reaches decoding/CSV integrity.
    header = bodies["invented-cpy.csv"].split(b"\n", 1)[0] + b"\n"
    bodies["invented-cpy.csv"] = header + body
    with pytest.raises(AtlasError, match=r"^file_integrity$"):
        parse(tmp_path, bodies=bodies)


@pytest.mark.parametrize("field", ["byte_bound_origin", "row_bound_origin"])
def test_fetch_pending_origin_without_transport(tmp_path, field):
    cfg = replace(loaded(), **{field: "pending"})

    def forbidden(_):
        raise AssertionError("pending origin reached transport")

    with pytest.raises(AtlasError, match=r"^bounds_unconfirmed$"):
        fetch_atlas(
            entry(), cfg, forbidden, stream, tmp_path, lambda: CLOCK, lambda _: None
        )


def test_selected_stored_md5_checked(tmp_path):
    result = acquire(tmp_path)
    directory = tmp_path / "atlas_complexity"
    body = plain_bodies()["invented-cpp-0.csv"].replace(b",0\n", b",1\n")
    digest = sha256(body).hexdigest()
    (directory / f"{digest}.csv").write_bytes(body)

    def tamper(manifest):
        name = "invented-cpp-0.csv"
        manifest["files"][name]["sha256"] = digest
        for group in (
            manifest["config"]["downloads"],
            manifest["config"]["first_read_files"],
        ):
            next(d for d in group if d["name"] == name)["observed_sha256"] = digest

    selected = rewrite(tmp_path, "atlas", result.digest, tamper)
    with pytest.raises(AtlasError, match=r"^file_md5$"):
        read_selected(tmp_path, selected)


def test_acquisition_set_order_does_not_choose_primary(tmp_path):
    raw = configuration()
    raw["downloads"].reverse()
    result = acquire(tmp_path, raw)
    release = read_selected(tmp_path, result.digest)
    expected = sha256(plain_bodies()["invented-cpy.csv"]).hexdigest()
    assert release.manifest["receipt"]["sha256"] == expected


def test_stream_prefix_limit():
    import eii_custodian.publicdata.atlas.fetch as fetch

    assert hasattr(fetch, "_bounded_chunks"), (
        "plain download must stop at the exact size plus one byte"
    )
    seen = []

    def chunks():
        seen.append("first")
        yield b"abcdef"
        seen.append("second")
        yield b"unused"

    assert b"".join(fetch._bounded_chunks(chunks(), 3)) == b"abcd"
    assert seen == ["first"]


@pytest.mark.parametrize("amount", [-1, 1])
def test_download_exact_bytes_guard(tmp_path, amount):
    from eii_custodian.publicdata.atlas.fetch import _download

    cfg = loaded()
    d = cfg.downloads[0]
    transport = changed_transport(lambda body: body[:-1] if amount < 0 else body + b"x")
    with pytest.raises(AtlasError, match=r"^file_bytes$"):
        _download(d, cfg, transport, tmp_path / d.name, lambda _: None)


@pytest.mark.parametrize("case", ["hops", "host", "scheme", "credentials", "port"])
def test_download_redirect_helper_is_used(tmp_path, case):
    from eii_custodian.publicdata.atlas.fetch import _download

    cfg = replace(loaded(), first_read_storage_host="www.data.gov.qa")
    d = cfg.downloads[0]

    @contextmanager
    def response(url):
        body = plain_bodies()[d.name]
        final = {
            "host": "https://unreviewed.invalid/file",
            "scheme": "http://www.data.gov.qa/file",
            "credentials": "https://" + "invented@" + "www.data.gov.qa/file",
            "port": "https://www.data.gov.qa:443/file",
        }.get(case, url)
        yield SimpleNamespace(
            final_url=final,
            hops=(url, url) if case == "hops" else (final,),
            declared_length=len(body),
            chunks=iter([body]),
        )

    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        _download(d, cfg, response, tmp_path / d.name, lambda _: None)


def test_direct_answer_with_storage_pin(tmp_path):
    from eii_custodian.publicdata.atlas.fetch import _download

    cfg = replace(loaded(), first_read_storage_host="dvn-cloud-iqss.s3.amazonaws.com")
    d = cfg.downloads[0]
    assert (
        _download(d, cfg, stream, tmp_path / d.name, lambda _: None)
        == "www.data.gov.qa"
    )


def test_download_set_missing_finished_grain():
    from eii_custodian.publicdata.atlas.config import FINISHED, download_set

    cfg = loaded()
    download_set(cfg.downloads, cfg.first_read_files)
    downloads = tuple(
        replace(d, kind=FINISHED[0], grains=(FINISHED[0],))
        if d.kind == FINISHED[1]
        else d
        for d in cfg.downloads
    )
    first = tuple(
        replace(d, grain=FINISHED[0]) if d.role == "grain" else d
        for d in cfg.first_read_files
    )
    with pytest.raises(AtlasError, match=r"^finished_grain$"):
        download_set(downloads, first)


@settings(deadline=None)
@given(
    st.lists(st.binary(max_size=128), max_size=8),
    st.integers(min_value=1, max_value=512),
)
def test_stream_prefix_property(chunks, size):
    from eii_custodian.publicdata.atlas.fetch import _bounded_chunks

    assert b"".join(_bounded_chunks(iter(chunks), size)) == b"".join(chunks)[: size + 1]


@pytest.mark.parametrize("field", ["rows_counted_on", "observed_sha256"])
def test_counted_proof_null(field):
    raw = counted()
    raw["downloads"][0][field] = None
    with pytest.raises(AtlasError, match=r"^row_bound_origin$"):
        Config.from_mapping(raw)


def test_under_row(tmp_path):
    cfg = loaded()
    first, *rest = cfg.downloads
    cfg = replace(cfg, downloads=(replace(first, rows=(3, 3)), *rest))
    with pytest.raises(AtlasError, match=r"^trade_count$"):
        parse(tmp_path, cfg)


def test_entry_download_set():
    cfg = loaded()
    with pytest.raises(AtlasError, match=r"^download_order$"):
        _entry_check(entry(), replace(cfg, downloads=cfg.downloads[:-1]))


def test_lead_counted_roundtrip(tmp_path):
    raw = counted()
    row = replace(entry(), row_count_min=None, row_count_max=None)
    result = acquire(tmp_path, raw, source=row)
    release = read_selected(tmp_path, result.digest)
    assert release.manifest["config"]["row_bound_origin"] == "lead_counted"
    assert release.manifest["raw"] == 5
    assert release.manifest["entry"]["row_count_min"] is None
    assert release.manifest["entry"]["row_count_max"] is None


@pytest.mark.parametrize("chunk", ["wrong type", b"x" * 65537])
def test_bounded_stream_keeps_chunk_refusal(tmp_path, chunk):
    from eii_custodian.publicdata.atlas.fetch import _download

    cfg = loaded()
    d = cfg.downloads[0]

    @contextmanager
    def response(url):
        yield SimpleNamespace(
            final_url=url, hops=(), declared_length=None, chunks=iter([chunk])
        )

    with pytest.raises(AtlasError, match=r"^stream_chunk$"):
        _download(d, cfg, response, tmp_path / d.name, lambda _: None)
