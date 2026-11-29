"""Invented eight-municipality frame used by the 2025 polygon tests."""

from __future__ import annotations

import io
import json
import zipfile

from custodian.tests.fixtures.frame.invented import invented_layer
from custodian.tests.test_frame_census import entry
from shapely.geometry import box, mapping

from eii_custodian.publicdata.fetch.receipts import commit_pair, sha256_hex, sidecar_for
from eii_custodian.publicdata.review.cache_fixture import select_fixture

RETRIEVED = "2026-11-14T00:00:00Z"


def store(cache, source, payload):
    body = json.dumps(payload).encode()
    digest = sha256_hex(body)
    sidecar = sidecar_for(
        source,
        digest=digest,
        nbytes=len(body),
        fetch_url=source.url,
        fetch_host=source.fetch_host,
        retrieved_utc=RETRIEVED,
        publisher=source.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="",
    )
    commit_pair(cache / source.key, digest, source.extension, body, sidecar)
    select_fixture(cache, str(sidecar["key"]), digest)
    return digest


def square(index):
    origin = (index - 1) * 0.05
    return (
        (origin, 0.0),
        (origin + 0.04, 0.0),
        (origin + 0.04, 0.04),
        (origin, 0.04),
        (origin, 0.0),
    )


def _properties(level, index):
    props = {
        "valid_on": "2026-01-01",
        "valid_to": None,
        "version": "invented",
        "lang": "en",
        "lang1": "ar",
        "lang2": None,
        "lang3": None,
        "area_sqkm": 1.0,
        "center_lon": (index - 1) * 0.05 + 0.02,
        "center_lat": 0.02,
    }
    codes = {
        0: "SYN",
        1: f"SYN{index:03d}",
        2: f"SYN{index:03d}{index:03d}",
        3: f"SYN{index:03d}{index:03d}{index:03d}",
    }
    names = {
        0: "Invented country",
        1: f"Invented municipality {index}",
        2: f"Invented zone {index}",
        3: f"Invented district {index}",
    }
    arabic = {
        0: "اسم تجريبي",
        1: f"اسم تجريبي {index}",
        2: f"اسم منطقة {index}",
        3: f"اسم حي {index}",
    }
    for rank in range(level + 1):
        props[f"adm{rank}_name"] = names[rank]
        props[f"adm{rank}_name1"] = arabic[rank]
        props[f"adm{rank}_name2"] = None
        props[f"adm{rank}_name3"] = None
        props[f"adm{rank}_pcode"] = codes[rank]
    return props


def _archive(count):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for level in (1, 2, 3):
            features = []
            for index in range(1, count + 1):
                polygon = box(*square(index)[0], *square(index)[2])
                features.append(
                    {
                        "type": "Feature",
                        "properties": _properties(level, index),
                        "geometry": mapping(polygon),
                    }
                )
            document = {
                "type": "FeatureCollection",
                "name": "Invented",
                "crs": {
                    "type": "name",
                    "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
                },
                "features": features,
            }
            member = zipfile.ZipInfo(
                f"qat_admin{level}.geojson", date_time=(1980, 1, 1, 0, 0, 0)
            )
            member.external_attr = 0o600 << 16
            member.compress_type = zipfile.ZIP_STORED
            archive.writestr(member, json.dumps(document))
    return stream.getvalue()


def _layer(source, count):
    features = []
    for index in range(1, count + 1):
        if source == "bnd_zone_2020":
            attributes = {
                **invented_layer(source)["features"][0]["attributes"],
                "ZONE_NO": index,
                "MUNICIPAL_CODE": str(index),
                "Municipality_En": f"Invented municipality {index}",
                "Municipality_Ar": f"اسم تجريبي {index}",
                "OBJECTID": index,
            }
        else:
            attributes = {
                **invented_layer(source)["features"][0]["attributes"],
                "DIST_NO": index,
                "DIST_KEY": index,
                "KEY_NO": index,
                "ENAME": f"Invented district {index}",
                "ANAME": f"اسم حي {index}",
                "OBJECTID": index,
            }
        features.append(
            {
                "attributes": attributes,
                "geometry": {"rings": [[[0, 0], [1, 0], [0, 1], [0, 0]]]},
            }
        )
    return {"count": count, "features": features}


def eight(tmp_path, rows, *, extra_names=()):
    review = tmp_path / "review"
    review.mkdir()
    names = ["name,municipality_code"]
    for index in range(1, 9):
        names.append(f"Invented municipality {index},{index}")
        names.append(f"اسم تجريبي {index},{index}")
    names.extend(extra_names)
    files = {
        "municipality_names.csv": "\n".join(names) + "\n",
        "greater_doha_municipalities.csv": "name\nInvented municipality 1\n",
        "zone_crosswalk.csv": (
            "zone_code,bnd_hdx,bnd_zone_2020,bnd_district_2020,status\n"
            + "".join(f"{i},{i},{i},{i},matched\n" for i in range(1, 9))
        ),
        "district_layer_aliases.csv": "zone_code,layer_name,hdx_name\n",
        "zones_without_districts.csv": "zone_code,reason\n",
        "showcase_gazetteer.yaml": "[]\n",
        "flagship_candidates.yaml": "[]\n",
    }
    for name, content in files.items():
        (review / name).write_text(content, encoding="utf-8")
    cache = tmp_path / "cache"
    sources = {
        "bnd_hdx": _archive(8),
        "bnd_zone_2020": json.dumps(_layer("bnd_zone_2020", 8)).encode(),
        "bnd_district_2020": json.dumps(_layer("bnd_district_2020", 8)).encode(),
    }
    entries = []
    for source_id, body in sources.items():
        source = entry(source_id)
        entries.append(source)
        digest = sha256_hex(body)
        sidecar = sidecar_for(
            source,
            digest=digest,
            nbytes=len(body),
            fetch_url=source.url,
            fetch_host=source.fetch_host,
            retrieved_utc=RETRIEVED,
            publisher=source.publisher,
            source_modified="",
            row_count=None,
            terms_sha256="",
        )
        commit_pair(cache / source.key, digest, source.extension, body, sidecar)
        select_fixture(cache, str(sidecar["key"]), digest)
    source = entry("bnd_muni_2025")
    digest = store(cache, source, rows)
    entries.append(source)

    class _Prepared:
        pass

    prepared = _Prepared()
    prepared.cache = cache
    prepared.review = review
    prepared.entries = tuple(entries)
    return prepared, prepared.entries, digest
