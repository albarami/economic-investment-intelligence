"""Read document 03 sections 7.2 and 7.3 into the release-registry shape.

The drift test compares this reading with release_registry.json. A part of a
row that is prose rather than a column is not a column. Four tables keep an
open tail: pub_register_company, pub_parcel, pub_tender and fdi_projects. A
tail that names fields with "as int" and "as string" lists those fields too.
"""

from __future__ import annotations

import re
from typing import Any

Column = dict[str, Any]
Table = dict[str, Any]

TYPE_RE = re.compile(
    r"decimal\(\d+,\d+\)|\bCnt\b|\bcell\b|\bbool\b|\binteger\b|\bint\b|\bdate\b|\bgeometry\b|\bstring\b"
)
NAME_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")


def split_top(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        if char == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(char)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    finish = text.index(end, begin + len(start))
    return text[begin:finish]


def manifest_class(raw: str) -> str:
    head = raw.split("(")[0].strip().lower()
    return head


def parse_catalogue(text: str) -> dict[str, dict[str, Any]]:
    body = section(text, "### 7.2 Table catalogue", "### 7.3 Columns")
    tables: dict[str, dict[str, Any]] = {}
    for line in body.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        name = cells[0].strip("`")
        key = tuple(NAME_RE.findall(cells[3]))
        tables[name] = {
            "class": manifest_class(cells[1]),
            "class_words": cells[1],
            "grain": cells[2],
            "key": key,
        }
    return tables


def logical_of(token: str) -> str:
    if token == "Cnt":
        return "cnt"
    if token == "integer":
        return "int"
    if token.startswith("decimal"):
        return token
    return token


def null_of(spec: str) -> str:
    if re.search(r"null when `?withheld`?", spec):
        return "null_when_withheld"
    if re.search(r"null when `?published`?", spec):
        return "null_when_published"
    if re.search(r"null when `?carried_forward`?", spec):
        return "null_when_carried_forward"
    if re.search(r"\(Y\b| Y:|;\s*Y\b|,\s*Y\b", spec):
        return "nullable"
    return "never"


def _y_values(group: str) -> tuple[str, ...]:
    """Closed names written after Y:, before the condition that limits them."""
    if not re.match(r"\s*Y\b", group):
        return ()
    if "subset of" in group or "for example" in group:
        return ()
    head = re.split(r"\b(when|where|null|only|unless)\b", group, maxsplit=1)[0]
    names = tuple(NAME_RE.findall(head))
    if names and all(
        re.fullmatch(r"Y+|YYYY([-/][A-Z0-9]+)*|UNDATED", item) for item in names
    ):
        return ()
    residue = re.sub(r"[,;:\s]|`[^`]*`|\bor\b|\bY\b", "", head)
    if names and residue == "":
        return names
    return ()


def closed_of(spec: str) -> tuple[str, ...]:
    # Section 7.3 names the source field here; PUB-48 keeps its published value.
    if spec == "`category` string (`basic_category`)":
        return ()
    # A closed pair may be `(8 or 9)` or `(8 or 9:` / `(8 or 9;` plus prose.
    or_pair = re.search(r"\((\d+) or (\d+)(?:\)|\s*[:;])", spec)
    if or_pair:
        return (or_pair.group(1), or_pair.group(2))
    # Names, then a colon or semicolon and prose, stay the closed list.
    prose_list = re.search(
        r"\(\s*((?:`[A-Za-z0-9_]+`\s*,\s*)*`[A-Za-z0-9_]+`)\s*[:;]"
        r"(?!\s*(?:`|or\s+`))",
        spec,
    )
    if prose_list:
        return tuple(NAME_RE.findall(prose_list.group(1)))
    numbered = re.search(r"\b([0-9]+), ([0-9]+) or ([0-9]+)\b", spec)
    if numbered:
        return (numbered.group(1), numbered.group(2), numbered.group(3))
    one_of = re.search(r"\bone of ", spec)
    if one_of:
        tail = spec[one_of.end() :].split("null otherwise")[0]
        found = tuple(NAME_RE.findall(tail))
        if found:
            return found
    match = re.search(r"\(([^()]*)\)", spec)
    if match is None:
        return ()
    group = match.group(1)
    listed = _y_values(group)
    if listed:
        return listed
    if re.search(r"\botherwise a\b", group) or re.search(
        r"null when|only on|minutes:|followed by|as published", group
    ):
        return ()
    either = re.match(r"\s*`([A-Za-z0-9_]+)` or `([A-Za-z0-9_]+)`", group)
    if either and "YYYY" not in group:
        return (either.group(1), either.group(2))
    if ";" in group:
        names: list[str] = []
        for part in group.split(";"):
            part = part.strip()
            if part.startswith("Y"):
                continue
            head = re.match(
                r"(?:or\s+)?((?:`[A-Za-z0-9_]+`\s*,\s*)*`[A-Za-z0-9_]+`)", part
            )
            if head:
                names.extend(NAME_RE.findall(head.group(1)))
        if names:
            return tuple(names)
    if re.search(r"\bY\b", group):
        return ()
    cut = re.split(
        r"\b(for|when|only|the|as|where|because|numbered|on every)\b", group
    )[0]
    names = NAME_RE.findall(cut)
    residue = re.sub(r"[,;:\s]", "", NAME_RE.sub("", cut))
    if names and residue == "":
        return tuple(names)
    return ()


def range_of(spec: str) -> tuple[str, str] | None:
    match = re.search(r"\((\d+) to (\d+)", spec)
    if match:
        return (match.group(1), match.group(2))
    if "above 0 and at most 1.000" in spec or "above 0 and at most 1" in spec:
        return ("0+", "1.000")
    return None


def _blank_ticks(text: str) -> str:
    return re.sub(r"`[^`]*`", lambda match: " " * len(match.group(0)), text)


def _pieces(segment: str) -> list[str]:
    """Comma-separated column pieces, keeping parentheses together."""
    pieces: list[str] = []
    for piece in split_top(segment, ","):
        buf: list[str] = []
        depth = 0
        index = 0
        while index < len(piece):
            char = piece[index]
            if char == "(":
                depth += 1
            elif char == ")" and depth:
                depth -= 1
            if depth == 0 and piece.startswith(" and `", index):
                cleaned = "".join(buf).strip()
                if cleaned:
                    pieces.append(cleaned)
                buf = []
                index += len(" and ")
                continue
            buf.append(char)
            index += 1
        cleaned = "".join(buf).strip()
        if cleaned:
            pieces.append(cleaned)
    return pieces


def _declares_column(piece: str) -> bool:
    matched = NAME_RE.match(piece)
    if matched is None:
        return False
    rest = piece[matched.end() :].lstrip()
    return rest == "" or rest.startswith("(") or TYPE_RE.match(rest) is not None


_UNIT_IDS = frozenset(
    {
        "unit_id",
        "origin_unit_id",
        "destination_unit_id",
        "work_unit_id",
        "home_unit_id",
        "from_unit_id",
        "to_unit_id",
    }
)
_YEAR = r"[0-9]{4}"
_MONTH = r"[0-9]{4}-(0[1-9]|1[0-2])"
_DAY = r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])"


def pattern_of(name: str, spec: str) -> str:
    """A pattern section 7.3 states for one column. unit_id stays a contract question."""
    if name in _UNIT_IDS:
        return ""
    if "<node_type>:<code>" in spec:
        return r"^[a-z_]+:[A-Za-z0-9_]+$"
    if "lin_" in spec:
        return r"^lin_[a-z0-9_]+$"
    if "fdi_" in spec and "16" in spec:
        return r"^fdi_[0-9a-f]{16}$"
    if "module.function@version" in spec:
        return r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*@.+$"
    if "vb1" in spec:
        return r"^vb[1-9][0-9]*$"
    if "`rl:`" in spec or (spec.startswith("`link_id`") and "seven-digit" in spec):
        return r"^rl:[0-9]{7}$"
    if "wp_" in spec and "five digits" in spec:
        return r"^wp_[0-9]{5}_[0-9]{5}$"
    if "YYYY-MM/YYYY-MM" in spec or "two adjacent months" in spec:
        return rf"^{_MONTH}/{_MONTH}$"
    if "YYYY-Qn" in spec:
        return rf"^{_YEAR}-Q[1-4]$"
    if "`YYYY`, `YYYY-MM` or `YYYY-MM-DD`" in spec:
        return rf"^({_YEAR}|{_MONTH}|{_DAY})$"
    # A day-only date. A row that also states `YYYY-MM` keeps the month rule.
    if "YYYY-MM-DD" in spec and "YYYY-MM" not in spec.replace("YYYY-MM-DD", ""):
        return rf"^{_DAY}$"
    if "YYYY-MM" in spec:
        return rf"^{_MONTH}$"
    if re.search(r"`YYYY`", spec):
        return rf"^{_YEAR}$"
    if "semicolon-separated subset of `sex` and `nationality`" in spec:
        return r"^$|^sex$|^nationality$|^sex;nationality$"
    return ""


def _one(piece: str) -> dict[str, Any] | str | None:
    piece = piece.rstrip(".")
    if not piece.startswith("`") or not _declares_column(piece):
        return "skip"
    matched = NAME_RE.match(piece)
    if matched is None:
        return None
    rest = piece[matched.end() :].lstrip()
    type_match = TYPE_RE.match(rest)
    logical = logical_of(type_match.group(0)) if type_match else "string"
    closed = closed_of(piece)
    if closed and all(
        re.fullmatch(r"Y+|YYYY([-/][A-Z0-9]+)*|UNDATED", item) for item in closed
    ):
        closed = ()
    return {
        "name": matched.group(1),
        "logical": logical,
        "null": null_of(piece),
        "closed": closed,
        "range": range_of(piece),
        "typed": type_match is not None or "as above" in piece,
        "pattern": pattern_of(matched.group(1), piece),
        "null_iff": None,
        "null_when": None,
        "inherited_from": "",
        "as_on": "",
    }


SHARE = (
    {"date_created", "date_refreshed", "date_closed"},
    {"band_from", "band_to"},
    {"lon", "lat"},
    {"name_en", "name_ar"},
    {"label_en", "label_ar"},
    {"title_en", "title_ar"},
    {"description_en", "description_ar"},
    {"estimate", "low", "high"},
    {"stayers", "joiners", "leavers"},
    {"height_rule", "setback_rule"},
    {"zone_number", "street_number", "building_number"},
    {"units_total", "units_published", "units_pooled", "units_withheld"},
    {"mean_silhouette", "mean_adjusted_rand"},
    {"sector", "sub_sector", "business_function", "project_type"},
)


def _share(names: set[str]) -> bool:
    return any(names <= group for group in SHARE)


def _bare(
    name: str,
    logical: str,
    *,
    typed: bool = True,
    bounds: tuple[str, str] | None = None,
    closed: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "name": name,
        "logical": logical,
        "null": "never",
        "closed": closed,
        "range": bounds,
        "typed": typed,
        "pattern": "",
        "null_iff": None,
        "null_when": None,
        "inherited_from": "",
        "as_on": "",
    }


_AND_TYPE = re.compile(
    r"`([A-Za-z_][A-Za-z0-9_]*)` and `([A-Za-z_][A-Za-z0-9_]*)`\s+(\S.*)\Z",
    re.DOTALL,
)
_AS_TYPE = re.compile(
    r"fields\s+((?:`[A-Za-z_][A-Za-z0-9_]*`(?:\s*,\s*|\s+and\s+))*`"
    r"[A-Za-z_][A-Za-z0-9_]*`)\s+as\s+(int|string)\b"
)


def _and_type(segment: str) -> list[dict[str, Any]] | None:
    """Two names share a type or an explicit 'each Y:' null rule."""
    matched = _AND_TYPE.match(segment)
    if matched is None:
        return None
    right = _one(f"`{matched.group(2)}` {matched.group(3)}")
    if not isinstance(right, dict) or (
        not right["typed"] and not matched.group(3).startswith("(each Y:")
    ):
        return None
    left = dict(right)
    left["name"] = matched.group(1)
    return [left, right]


def _fields_named_as(segment: str) -> list[dict[str, Any]]:
    """Columns a tail names with 'as int' or 'as string', each nullable."""
    columns: list[dict[str, Any]] = []
    for match in _AS_TYPE.finditer(segment):
        logical = logical_of(match.group(2))
        for name in NAME_RE.findall(match.group(1)):
            column = _bare(name, logical)
            column["null"] = "nullable"
            columns.append(column)
    return columns


def parse_segment(segment: str) -> tuple[list[dict[str, Any]], str]:
    if "withdrawn" in segment:
        return [], ""
    if "as nullable columns under their own names" in segment:
        return _fields_named_as(segment), "open"
    if segment.startswith("the area and time keys") or segment.startswith(
        "the keys of"
    ):
        listed = segment[segment.find("(") :] if "(" in segment else ""
        names = NAME_RE.findall(listed.split(")")[0])
        return [{"name": name, "inherit": True, "spec": segment} for name in names], ""
    if (
        segment.startswith("the fields of")
        or segment.startswith("every further")
        or segment.startswith("and every further")
    ):
        return [], "open"
    if "published dates" in segment:
        return [], "open-dates"
    if segment.startswith("plus the scalar"):
        return [], "store-scalars"
    if not segment.startswith("`"):
        if ":" in segment:
            tail = segment.split(":", 1)[1].strip()
            if tail.startswith("`"):
                found, note = parse_segment(tail)
                return found, note
        return [], ""
    # One phrase states three columns with two different types.
    if segment.startswith("`day_type`, `hour` int, `summer` bool"):
        return [
            _bare("day_type", "string", typed=False),
            _bare("hour", "int", bounds=("0", "23")),
            _bare("summer", "bool"),
        ], ""
    joined = _and_type(segment)
    if joined is not None:
        return joined, ""
    pieces = _pieces(segment)
    parsed = [_one(piece) for piece in pieces]
    if any(item is None for item in parsed):
        return [], "unparsed:" + segment[:80]
    columns = []
    prose = False
    for item in parsed:
        if item == "skip":
            prose = True
            continue
        if prose or not isinstance(item, dict):
            continue
        columns.append(item)
    mentioned = re.search(r"as on `([A-Za-z0-9_]+)`", segment)
    if mentioned and columns:
        columns[-1]["as_on"] = mentioned.group(1)
    if len(columns) > 1 and _share({str(item["name"]) for item in columns}):
        donor = next((item for item in columns if item["typed"]), None)
        if donor is None:
            return columns, ""
        for item in columns:
            item["logical"] = donor["logical"]
            item["null"] = donor["null"]
            item["closed"] = donor["closed"]
            item["range"] = donor["range"]
    return columns, ""


def parse_columns(text: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    body = section(text, "### 7.3 Columns", "The following closed lists")
    notes: list[str] = []
    tables: dict[str, dict[str, Any]] = {}
    for line in body.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        names = NAME_RE.findall(cells[0])
        raw = cells[1]
        if raw.strip() == "section 10":
            for name in names:
                tables[name] = {"open": False, "columns": [], "note": "section-10"}
            continue
        columns: list[dict[str, Any]] = []
        open_tail = False
        for segment in split_top(raw, ";"):
            parsed, note = parse_segment(segment)
            if note == "open" or note == "open-dates":
                open_tail = True
                notes.append(f"{names}: {note}: {segment[:100]}")
            elif note.startswith("unparsed"):
                notes.append(f"{names}: {note}")
            elif note:
                notes.append(f"{names}: {note}")
            columns.extend(parsed)
        _sentence_rules(names, raw, columns)
        # month_change: the sentence applies to every component
        if "every component is null when" in raw:
            for column in columns:
                if column["name"] in {
                    "stayers",
                    "joiners",
                    "leavers",
                    "stayer_wage_index",
                }:
                    column["null"] = "null_when_carried_forward"
        for name in names:
            tables[name] = {"open": open_tail, "columns": columns}
    return tables, notes


def _column(columns: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    for column in columns:
        if column.get("name") == name:
            return column
    return None


def _names_between(raw: str, start: str, end: str) -> set[str]:
    begin = raw.find(start)
    if begin < 0:
        return set()
    finish = raw.find(end, begin + len(start))
    piece = raw[begin:] if finish < 0 else raw[begin:finish]
    return set(NAME_RE.findall(piece))


def _sentence_rules(names: list[str], raw: str, columns: list[dict[str, Any]]) -> None:
    """Conditional nulls section 7.3 states in a sentence rather than a type."""
    if "release_unit" in names:
        resolution = _column(columns, "resolution")
        if resolution is not None:
            resolution["null"] = "nullable"
            resolution["null_iff"] = {
                "column": "unit_kind",
                "in": ["remainder", "municipality", "national"],
            }
        municipality = _column(columns, "municipality_code")
        if municipality is not None:
            municipality["null"] = "nullable"
            municipality["null_iff"] = {"column": "unit_kind", "in": ["national"]}
    if "zone_type" in names:
        area = _column(columns, "area_type")
        if area is not None:
            area["null"] = "nullable"
            area["null_iff"] = {"column": "type_status", "not_in": ["typed"]}
    if "source_registry" in names:
        for field in ("url", "licence_basis"):
            column = _column(columns, field)
            if column is None:
                continue
            column["null"] = "nullable"
            column["null_iff"] = {
                "column": "kind",
                "in": ["synthetic_feed", "simulation_output"],
            }
    if "other kind of row is null" not in raw:
        return
    shared = set(NAME_RE.findall(raw.split("on an `all` row")[0]))
    all_names = _names_between(raw, "on an `all` row", "on a unit-type row") - shared
    unit_names = (
        _names_between(raw, "on a unit-type row", "a column of the other") - shared
    )
    for column in columns:
        if column["name"] in unit_names:
            column["null"] = "nullable"
            if column["name"] == "price_basis":
                column["null_iff"] = {"column": "unit_type", "in": ["all"]}
            else:
                column["null_when"] = {"column": "unit_type", "in": ["all"]}
        elif column["name"] in all_names and column["name"] != "unit_type":
            column["null"] = "nullable"
            if column["name"] == "land_deal_count":
                column["null_iff"] = {"column": "unit_type", "not_in": ["all"]}
            else:
                column["null_when"] = {"column": "unit_type", "not_in": ["all"]}


def parse_graph(text: str) -> dict[str, dict[str, Any]]:
    """Read graph_node and graph_edge from section 10, including the type tables."""
    body = section(
        text, "## 10. The economic graph", "## 11. Lineage and source registry"
    )
    tables: dict[str, dict[str, Any]] = {}
    for name in ("graph_node", "graph_edge"):
        line = _wrapped_definition(body, name)
        if not line:
            tables[name] = {"open": False, "columns": [], "note": "section-10"}
            continue
        columns: list[dict[str, Any]] = []
        for segment in split_top(line, ";"):
            parsed, _note = parse_segment(segment)
            columns.extend(parsed)
        kind = "node_type" if name == "graph_node" else "edge_type"
        listed = _markdown_codes(body, kind)
        column = _column(columns, kind)
        if column is not None and listed:
            column["closed"] = listed
        tables[name] = {"open": False, "columns": columns, "note": ""}
    return tables


def _wrapped_definition(body: str, name: str) -> str:
    """Join a section 10 definition that the document wraps across lines."""
    collected: list[str] = []
    started = False
    for line in body.splitlines():
        if not started:
            prefix = f"`{name}`:"
            if line.startswith(prefix):
                started = True
                collected.append(line[len(prefix) :].strip())
            continue
        if not line.strip() or line.startswith("|") or line.startswith("`graph_"):
            break
        collected.append(line.strip())
    return " ".join(collected)


def _markdown_codes(body: str, header: str) -> tuple[str, ...]:
    found: list[str] = []
    armed = False
    for line in body.splitlines():
        if not line.startswith("|"):
            if armed and found:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells:
            continue
        if cells[0].strip("`") == header:
            armed = True
            continue
        if armed and set(cells[0]) <= {"-", ":"}:
            continue
        if armed:
            code = cells[0].strip("`")
            if code:
                found.append(code)
    return tuple(found)


def parse_release_contract(text: str) -> dict[str, dict[str, Any]]:
    """Return every section 7.2 table, plus the store-only release_manifest."""
    from eii_custodian.conformance.release_columns import finish

    catalogue = parse_catalogue(text)
    columns, _notes = parse_columns(text)
    columns.update(parse_graph(text))
    finish(catalogue, columns)
    parsed: dict[str, dict[str, Any]] = {}
    order = list(catalogue) + [name for name in columns if name not in catalogue]
    for name in order:
        meta = catalogue.get(name)
        spec = columns[name]
        parsed[name] = {
            "class": meta["class"] if meta is not None else "store",
            "grain": meta["grain"] if meta is not None else "manifest entry",
            "key": list(meta["key"]) if meta is not None else ["table_name"],
            "open": bool(spec["open"]),
            "parquet_catalogue": name in catalogue,
            "columns": [
                {
                    "name": column["name"],
                    "logical": column["logical"],
                    "null": column["null"],
                    "closed": list(column["closed"] or []),
                    "low": None if not column["range"] else column["range"][0],
                    "high": None if not column["range"] else column["range"][1],
                    "pattern": column.get("pattern") or "",
                    "null_iff": column.get("null_iff"),
                    "null_when": column.get("null_when"),
                    "inherited_from": column.get("inherited_from") or "",
                }
                for column in spec["columns"]
                if not column.get("inherit")
            ],
        }
    return parsed


def parse_notes(text: str) -> tuple[str, ...]:
    """Name the column-row fragments the parser does not turn into columns."""
    _catalogue, notes = parse_columns(text)
    return tuple(notes)
