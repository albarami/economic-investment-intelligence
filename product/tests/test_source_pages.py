"""Decision 0304. Only a verified lineage answer gains publisher links."""

import hashlib
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from product.tests.public_http_support import Client
from product.tests.release_answer_bytes import FACT_ID, GOOD_LINEAGE_BODY
from product.tests.test_point_context_http import HERO, RING, area, ask
from product.tests.test_point_context_http import client as client
from product.tests.test_point_context_http import mounted as mounted
from product.tests.test_sheet_answers import CALL_ID

from eii_product.api import release
from eii_product.api.app import create_app

PAGE = "https://publisher.invalid/guide"
PAGES = {
    "single": PAGE,
    "absent": None,
    "many/a": "https://publisher.invalid/first",
    "many/b": "https://publisher.invalid/second",
}


@pytest.fixture
def table(monkeypatch, tmp_path):
    path = tmp_path / "source_pages.json"
    monkeypatch.setattr(release, "SOURCE_PAGES", path, raising=False)
    return path


@pytest.mark.parametrize("artefact", [False, True])
def test_lineage_pages(table, artefact):
    table.write_text(json.dumps(PAGES))
    chain = json.loads(GOOD_LINEAGE_BODY)
    source = chain["sources"][0]
    source.pop("publisherPage", None)
    ids = ["single", "absent", "single/part", "many/a", "many/b", "many/other", "new"]
    chain["lineage"]["sourceIds"] = ids
    chain["sources"] = [dict(source, sourceId=key) for key in ids]
    if artefact:
        chain["lineage"].pop("tableName")
        chain["lineage"].update(
            link="artefact", artefactPath="invented.json", artefactSha256="aa" * 32
        )
    app = FastAPI()
    mount = SimpleNamespace(opened=lambda _key, _seat: chain)
    app.include_router(release.build_release_router(mount))
    answer = Client(app).get(f"/api/facts/{FACT_ID}/lineage")
    assert answer.status_code == 200
    pages = [PAGE, None, PAGE, PAGES["many/a"], PAGES["many/b"], None, None]
    expected = [
        dict(row, publisherPage=page)
        for row, page in zip(chain["sources"], pages, strict=True)
    ]
    assert answer.json() == {**chain, "sources": expected}
    assert all("publisherPage" not in row for row in chain["sources"])


def test_layer_and_point_bytes(client):
    pin = area(client, RING)
    with patch("eii_product.api.results.uuid4", return_value=CALL_ID):
        layer = client.get(HERO)
        point = ask(client, pin)
    for response in (layer, point):
        assert response.status_code == 200
        assert response.json()["payload"]["sources"]
        assert b"publisherPage" not in response.content
    assert [hashlib.sha256(r.content).hexdigest() for r in (layer, point)] == [
        "3c5f07b9171e51dcd317a953836c5461cfc6f1b3791d953de708d0e4c2fbed79",
        "a3ce0994e9bf1cf799342556488700c7d023675c8c2cf34575a0c7763f8cb973",
    ]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "{",
        "[]",
        "[null]",
        "{}",
        '{"a": null, "a": null}',
        '{"a": 2}',
        '{"a": ""}',
        '{"a": "http://publisher.invalid"}',
        '{"a": "https:///guide"}',
        '{"a": "https://name@[2001:db8::1]/"}',
        '{"a": "https://publisher.invalid:0/"}',
        '{"a": "https://publisher.invalid/a b"}',
    ],
)
def test_broken_table_stops_startup(table, bad):
    if bad is not None:
        table.write_text(bad)
    with pytest.raises(ValueError, match=r"^source_pages_invalid$"):
        create_app(table.parent, fc_setting_reader=lambda: None)
