"""Entirely invented Atlas plain CSV files. Finished files only; values are not a publisher's."""

from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace

from eii_custodian.publicdata.fetch.cadence import Cadence
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.transport import Response

CPY_URL = "https://www.data.gov.qa/invented-cpy.csv"
CPP_URL = "https://www.data.gov.qa/invented-cpp-0.csv"
PAGE = "https://www.data.gov.qa/invented-atlas-page"
CPY_MEMBERS = {
    "invented-cpy-country.csv": "code,name\n00Q,Invented target\n00A,Invented partner\n00B,Invented other\n",
    "invented-cpy-product.csv": "code,description,revision\n000001,Invented product,invented-HS-A\n",
    "invented-cpy.csv": (
        "year,country,product,revision,export_value\n"
        "2091,00Q,000001,invented-HS-A,-123456.654321\n"
        "2091,00A,000001,invented-HS-A,NA\n"
    ),
}
CPP_MEMBERS = {
    "invented-cpp-country.csv": (
        "code,name\n00Q,Invented target\n00A,Invented partner\n00B,Invented other\n"
    ),
    "invented-cpp-product.csv": "code,description,revision\n000001,Invented product,invented-HS-A\n",
    "invented-cpp.csv": (
        "year,reporter,partner,product,revision,export_value\n"
        "2091,00Q,00A,000001,invented-HS-A,0\n"
        "2091,00A,00Q,000001,invented-HS-A,1.000000\n"
        "2091,00A,00B,000001,invented-HS-A,0.000000\n"
    ),
}


def entry():
    return replace(
        load_registry()[0],
        refetch=Cadence("none", "frequency_unconfirmed", ""),
        key="atlas_complexity",
        source_id="atlas_complexity",
        slug="",
        kind="https_file",
        title_en="Invented Atlas",
        publisher="Invented publisher",
        url=CPY_URL,
        landing_url=PAGE,
        fetch_host="www.data.gov.qa",
        terms_url="",
        licence_id="unconfirmed",
        licence_basis="owner_decision",
        decision_record="0026",
        terms_words="terms to be read",
        terms_read_on="2026-11-16",
        commit_allowed=False,
        nightly_live_fetch=True,
        skip_reason="",
        extension="csv",
        columns=(("year", "integer"),),
        row_count_min=5,
        row_count_max=5,
        period_first="2091",
        period_last="2091",
        period_field="year",
        release_tables=(
            "pub_atlas_country_product_year",
            "pub_atlas_cpy_country",
            "pub_atlas_cpy_product",
            "pub_atlas_country_partner_product_year",
            "pub_atlas_cppy_country",
            "pub_atlas_cppy_product",
        ),
        reconciliation="open",
        caveat_keys=("atlas_finished_only",),
        public_splits=(),
    )


def metadata(url: str) -> Response:
    return Response(url, b"Invented publisher page", ())


@contextmanager
def stream(url: str):
    body = plain_bodies()[url.rsplit("/", 1)[-1]]
    yield SimpleNamespace(
        final_url=url, hops=(), declared_length=len(body), chunks=iter([body])
    )


def _base_configuration() -> dict[str, object]:
    from hashlib import sha256

    return {
        "config_version": "atlas-v1",
        "method_version": "v1",
        "source_version": "invented-atlas-release",
        "access": "visitor",
        "confirmed": True,
        "byte_bound_origin": "source_evidence",
        "row_bound_origin": "assumption",
        "finished_only": True,
        "reviewed_urls": [CPY_URL, CPP_URL, PAGE],
        "first_read_storage_host": "",
        "first_read_files": [],
        "first_read_datasets": [],
        "publisher": "Invented publisher",
        "page": PAGE,
        "page_sha256": sha256(b"Invented publisher page").hexdigest(),
        "attribution": "Invented publisher, invented release",
        "evidence": "invented fixture only",
        "licence_words": "invented licence words",
        "hs_revision": "invented-HS-A",
        "publisher_mapping": "pending",
        "qatar_key": "00Q",
        "country_width": 3,
        "product_width": 6,
        "period_first": 2091,
        "period_last": 2091,
        "year_selection": "native",
        "raw_rows": [5, 5],
        "measures": [
            {
                "name": "export_value",
                "total_digits": 12,
                "fractional_digits": 6,
                "signed": True,
                "missing": ["NA"],
                "unit": "invented-finished-unit",
            }
        ],
    }


def plain_bodies(cpy=None, cpp=None):
    """Keep the invented cells; partition partner rows across four files."""
    cpy = CPY_MEMBERS if cpy is None else cpy
    cpp = CPP_MEMBERS if cpp is None else cpp
    lines = cpp["invented-cpp.csv"].splitlines(keepends=True)
    bodies = {"invented-cpy.csv": cpy["invented-cpy.csv"].encode()}
    for index in range(4):
        rows = lines[1:][index::4]
        bodies[f"invented-cpp-{index}.csv"] = (lines[0] + "".join(rows)).encode()
    country = (
        cpy["invented-cpy-country.csv"]
        if cpy["invented-cpy-country.csv"] != CPY_MEMBERS["invented-cpy-country.csv"]
        else cpp["invented-cpp-country.csv"]
    )
    bodies["invented-country.csv"] = country.encode()
    product = (
        cpy["invented-cpy-product.csv"]
        if cpy["invented-cpy-product.csv"] != CPY_MEMBERS["invented-cpy-product.csv"]
        else cpp["invented-cpp-product.csv"]
    )
    bodies["invented-product.csv"] = product.encode()
    return bodies


def _prototypes():
    return [
        dict(
            kind="country_product_year",
            header="year,country,product,revision,export_value".split(","),
            columns=dict(
                zip(
                    "year,country,product,revision,export_value".split(","),
                    "year,country_code,product_code,hs_revision,export_value".split(
                        ","
                    ),
                    strict=True,
                )
            ),
        ),
        dict(
            kind="country_partner_product_year",
            header="year,reporter,partner,product,revision,export_value".split(","),
            columns=dict(
                zip(
                    "year,reporter,partner,product,revision,export_value".split(","),
                    "year,reporter_code,partner_code,product_code,hs_revision,export_value".split(
                        ","
                    ),
                    strict=True,
                )
            ),
        ),
        dict(
            kind="country",
            header=["code", "name"],
            columns={"code": "country_code", "name": "source_name"},
        ),
        dict(
            kind="product",
            header=["code", "description", "revision"],
            columns={
                "code": "product_code",
                "description": "source_description",
                "revision": "hs_revision",
            },
        ),
    ]


def configuration() -> dict[str, object]:
    from hashlib import md5, sha256

    raw = _base_configuration()
    prototypes = _prototypes()
    raw["grain_rows"] = {
        "country_product_year": [2, 2],
        "country_partner_product_year": [3, 3],
    }
    raw["first_read_datasets"] = [
        dict(
            pid="doi:10.0000/INVENTED-A",
            title="Invented dataset",
            version="1",
            release_time="2091-01-01T00:00:00Z",
            licence_words="Invented licence",
        )
    ]
    downloads = []
    first = []
    for index, (name, body) in enumerate(plain_bodies().items()):
        prototype = prototypes[0 if index == 0 else 1 if index < 5 else index - 3]
        kind = prototype["kind"]
        grains = (
            [kind]
            if kind.endswith("_year")
            else ["country_product_year", "country_partner_product_year"]
        )
        url = "https://www.data.gov.qa/" + name
        count = len(body.splitlines()) - 1
        downloads.append(
            dict(
                name=name,
                kind=kind,
                grains=grains,
                url=url,
                bytes=len(body),
                md5=md5(body).hexdigest(),
                observed_sha256=sha256(body).hexdigest(),
                rows=[count, count],
                rows_counted_on="",
                columns=prototype["columns"],
                header=prototype["header"],
            )
        )
        first.append(
            dict(
                name=name,
                role="grain" if kind.endswith("_year") else kind + "_dictionary",
                grain=grains[0],
                url=url,
                bytes=len(body),
                md5=md5(body).hexdigest(),
                dataset="doi:10.0000/INVENTED-A",
                observed_sha256=sha256(body).hexdigest(),
                retrieved_on="2091-01-01",
                observed_header=prototype["header"],
            )
        )
    raw["downloads"] = downloads
    raw["first_read_files"] = first
    raw["reviewed_urls"] = [PAGE, *(item["url"] for item in downloads)]
    return raw


def bind_bodies(raw, bodies):
    """Retarget declared invented file identities for a semantic row plant."""
    from hashlib import md5, sha256

    for group in (raw["downloads"], raw["first_read_files"]):
        for item in group:
            body = bodies[item["name"]]
            item.update(
                bytes=len(body),
                md5=md5(body).hexdigest(),
                observed_sha256=sha256(body).hexdigest(),
            )
    return raw


def parse_contents(tmp_path, cpy, cpp, raw):
    from eii_custodian.publicdata.atlas.config import Config
    from eii_custodian.publicdata.atlas.parse import parse_files

    tmp_path.mkdir(parents=True, exist_ok=True)
    bodies = plain_bodies(cpy, cpp)
    cfg = Config.from_mapping(bind_bodies(raw, bodies))
    return parse_files(write_files(tmp_path, bodies), cfg, tmp_path / "out")


def write_files(tmp_path, bodies=None):
    """Write only the invented plain files under the caller's temporary path."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    bodies = plain_bodies() if bodies is None else bodies
    paths = {}
    for name, body in bodies.items():
        path = tmp_path / name
        path.write_bytes(body)
        paths[name] = path
    return paths
