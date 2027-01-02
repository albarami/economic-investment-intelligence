"""DAT-141 and DAT-169 schema scan over the repository's structured schemas."""

from __future__ import annotations

import ast
import json
import re
import shutil
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from custodian.tests.repository_root import repository_root

REPO = repository_root(Path(__file__))
SCAN_ROOTS = (
    REPO / "custodian" / "src",
    REPO / "product" / "src",
    REPO / "contracts",
)
REGISTRY = REPO / "custodian" / "publicdata" / "sources.yaml"
WORLDPOP_FILES = 40


def _names(text: str) -> frozenset[str]:
    return frozenset(text.split())


DENIED_FIELDS: dict[str, frozenset[str]] = {
    "sex": _names(
        "sex sexe sex_code sex_id sex_at_birth gender gender_code gender_id"
        " gender_identity is_female is_male female male"
    ),
    "nationality": _names(
        "nationality nationality_code nationality_id nationality_group"
        " nationality_group_code citizenship citizenship_code"
        " establishment_nationality country_of_citizenship country_of_birth"
    ),
    "ethnicity": _names("ethnicity ethnic ethnic_code ethnic_group ethnicity_group"),
    "religion": _names("religion religion_code religious_group sect"),
    "language": _names(
        "language language_code native_language mother_tongue preferred_language"
    ),
    "age": _names(
        "age age_band age_band_code age_bracket age_code age_group age_range"
        " age_years birth_year date_of_birth dob"
    ),
}
DENIED_BY_NAME = {
    name: category for category, names in DENIED_FIELDS.items() for name in names
}
CONTRACT_SUBJECTS: dict[str, str] = {
    "business_register.v1": "business",
    "employment.v1": "employment",
    "wages.v1": "payroll",
    "residence.v1": "residence",
    "mobility.v1": "mobility",
    "release.v1": "protected",
    "area.v1.schema.json": "protected",
}
SPLIT_ADMITTED_COLUMNS: dict[str, frozenset[str]] = {
    "sex": frozenset({"sex", "gender"}),
    "nationality": frozenset({"nationality"}),
}
CONTEXT_MARKERS: dict[str, frozenset[str]] = {
    "worker": _names(
        "worker workers workforce employee employees employment payroll"
        " wage wages salary salaries pay"
    ),
    "residence": _names(
        "residence residences resident residents dwelling dwellings household"
        " households"
    ),
    "company": _names(
        "company companies firm firms establishment establishments employer"
        " employers business businesses"
    ),
    "protected": _names("protected privacy suppressed confidential sensitive"),
    "movement": _names(
        "movement movements mobility od trip trips visit visits visitor visitors"
    ),
    "presence": _names("presence footfall occupancy"),
    "flow": _names("flow flows origin destination"),
    "generator": _names("generator generators worldgen synthetic simulation simulated"),
    "worldpop": _names("worldpop agesex"),
}
PERSON_LEVEL_MARKERS = _names(
    "person persons individual individuals device devices trip trips microdata"
)
JOIN_KEY_MARKERS = _names(
    "worker_id resident_id residence_id company_id establishment_id"
    " registration_number person_id device_id trip_id"
)
BLOCKING_CONTEXTS = _names("protected worker residence company")
MOVEMENT_FOLDER = ("custodian", "src", "eii_custodian", "mobility")
type InputFields = dict[tuple[tuple[str, ...], str], frozenset[str]]
# The two classes that carry the aggregate margins of the splits, each in its own
# file and with exactly these fields, spelled so. The file is its whole path from
# the repository root: the same name in a copy of the folders is refused.
MOVEMENT_INPUTS: InputFields = {
    ((*MOVEMENT_FOLDER, "inputs.py"), "CheckedInputs"): _names(
        "ages genders nationality"
    ),
    ((*MOVEMENT_FOLDER, "models.py"), "PresenceRequest"): _names(
        "age_chain nationality nationality_groups"
    ),
}
CALIBRATION_FOLDER = (
    "custodian",
    "src",
    "eii_custodian",
    "worldgen",
    "calibration",
)
# The classes through which the world build takes and checks the aggregate calibration
# tables of decisions 0022, 0036, 0037 and 0241: the whole nationality-group mix,
# the whole gender mix or its absence, and the word that says whether gender was
# drawn. No person stands in them. The file and the fields hold as exactly as those
# of the movement inputs.
CALIBRATION_INPUTS: InputFields = {
    ((*CALIBRATION_FOLDER, "further.py"), "FurtherInputs"): _names(
        "nationality gender"
    ),
    ((*CALIBRATION_FOLDER, "selection.py"), "Selection"): _names("gender_draw"),
    # The check of the calibration (S4-T12): the declared gender mix that a plan
    # holds, the written nationality-draw declaration, and two switches that can
    # only refuse. No person stands in them.
    ((*CALIBRATION_FOLDER, "fit.py"), "FitPlan"): _names(
        "employment_gender nationality_draw"
    ),
    ((*CALIBRATION_FOLDER, "fit.py"), "FitInputs"): _names("nationality_draw"),
    ((*CALIBRATION_FOLDER, "fit.py"), "SourcePolicy"): _names(
        "subdivide_nationality public_sex_worker_anchor"
    ),
    # The column names of one published count of residents by age and municipality.
    # The file holds counts of the source and no person; the names are only read.
    ((*CALIBRATION_FOLDER, "population_ages.py"), "AGE_FIELDS"): _names(
        "age_groups_in_years"
    ),
}
# The four requests that hand a feed file to the ordinary checks. Their one field
# holds the closed list of permitted nationality-group words that the feed check
# compares against: no person, no row and no count stands in it. Each entry is one
# class of one file with this one field, spelled so.
WORLDGEN_FOLDER = ("custodian", "src", "eii_custodian", "worldgen")
SWAP_INPUTS: InputFields = {
    ((*MOVEMENT_FOLDER, "swap.py"), "SwapRequest"): _names("nationality_groups"),
    ((*WORLDGEN_FOLDER, "adapters", "employment_swap.py"), "EmploymentSwapRequest"): (
        _names("nationality_groups")
    ),
    ((*WORLDGEN_FOLDER, "adapters", "residence_swap.py"), "SwapRequest"): _names(
        "nationality_groups"
    ),
    ((*WORLDGEN_FOLDER, "adapters", "wage_swap.py"), "WageSwapRequest"): _names(
        "nationality_groups"
    ),
}
# The one class that hands the inputs of a run to its steps (decisions 0022, 0036
# and 0037): the state of the whole gender mix, or that none was drawn, and the
# written declaration of its words. No person, no row and no count stands in it.
STEP_INPUTS: InputFields = {
    ((*WORLDGEN_FOLDER, "run_steps.py"), "StepInputs"): _names(
        "gender gender_declaration"
    ),
}
REGISTRY_FILE = ("custodian", "publicdata", "sources.yaml")
WORLDPOP_AGES = ("00", "01", *(f"{age:02}" for age in range(5, 95, 5)))
# The records that rules 8 and 10, DAT-141 and decisions 0022 and 0037 name: each by
# its whole path from the repository root and its whole name, with exactly these fields.
RECORD_FIELDS: InputFields = {
    ((*WORLDGEN_FOLDER, "employment", "stock.py"), "DECEMBER_SPELL_COLUMNS"): _names(
        "nationality_group gender"
    ),
    ((*WORLDGEN_FOLDER, "register", "reader.py"), "RegisterCompany"): _names(
        "establishment_nationality"
    ),
    (
        ("contracts", "business_register.v1", "establishment.schema.json"),
        "establishment.schema",
    ): _names("establishment_nationality"),
    (
        ("contracts", "employment.v1", "employment_spell.schema.json"),
        "employment_spell.schema",
    ): _names("nationality_group gender"),
    (REGISTRY_FILE, "biz_register"): _names(
        "establishment_nationality establishment_nationality_ar"
    ),
    **{
        (REGISTRY_FILE, f"worldpop_qat_agesex/2025/{sex}/{age}"): _names("sex age_code")
        for sex in ("f", "m")
        for age in WORLDPOP_AGES
    },
}
COLUMN_COLLECTION_NAMES = _names("columns fields schema header names")
SQL_CONSTRAINTS = _names("primary foreign unique check constraint key index exclude")
CREATE_TABLE = re.compile(
    r"\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?([A-Za-z_][A-Za-z0-9_.$]*)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Schema:
    """One discovered record, table or column collection."""

    path: str
    name: str
    fields: tuple[str, ...]
    kind: str
    context: tuple[str, ...]
    splits: tuple[str, ...] = ()


@dataclass(frozen=True)
class Violation:
    """One denied field on one discovered schema."""

    path: str
    schema: str
    field: str
    category: str


@dataclass(frozen=True)
class Scan:
    """Everything the scan discovered and everything it refused."""

    schemas: tuple[Schema, ...]
    violations: tuple[Violation, ...]
    worldpop_declarations: tuple[tuple[str, str, str], ...]


def _tokens(name: str) -> tuple[str, ...]:
    """Split camelCase and snake_case into lower-case parts."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    spaced = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", spaced)
    return tuple(part for part in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if part)


def _normalised(name: str) -> str:
    return "_".join(_tokens(name))


def _contexts(tokens: tuple[str, ...]) -> frozenset[str]:
    found = {
        group for group, markers in CONTEXT_MARKERS.items() if markers & set(tokens)
    }
    return frozenset(found)


def _input_fields(
    schema: Schema,
    repository: Path,
    *inputs: InputFields,
) -> frozenset[str]:
    """The fields of the named inputs, each in its exact spelling only."""
    path = Path(schema.path)
    if not path.is_relative_to(repository):
        return frozenset()
    file = path.relative_to(repository).parts
    admitted = frozenset[str]().union(
        *(table.get((file, schema.name), frozenset()) for table in inputs)
    )
    other = [field for field in schema.fields if field not in admitted]
    return admitted.difference(*(_admission_names(field) for field in other))


def _swap_fields(schema: Schema, repository: Path) -> frozenset[str]:
    """The word list of a named swap request, never beside a field of one person."""
    for field in schema.fields:
        if _normalised(field) in JOIN_KEY_MARKERS:
            return frozenset()
        if PERSON_LEVEL_MARKERS & set(_tokens(field)):
            return frozenset()
    return _input_fields(schema, repository, SWAP_INPUTS)


def _allowed(
    schema: Schema, contexts: frozenset[str], repository: Path
) -> frozenset[str]:
    """The fields that a named record may hold. No word of a path or a name opens one.

    Each table of permissions holds whole paths and whole names. A record inside a
    class or a function has its owners in its name, so it takes no permission of a
    record at the top of the file. In its context the owners can only forbid or flag.
    """
    allowed = _input_fields(schema, repository, RECORD_FIELDS)
    allowed |= _swap_fields(schema, repository)
    if contexts & BLOCKING_CONTEXTS:
        return allowed
    if PERSON_LEVEL_MARKERS & set(schema.context):
        return frozenset()
    if any(_normalised(field) in JOIN_KEY_MARKERS for field in schema.fields):
        return frozenset()
    return allowed | _input_fields(
        schema, repository, MOVEMENT_INPUTS, CALIBRATION_INPUTS, STEP_INPUTS
    )


@pytest.mark.parametrize(
    "field", ["gender", "gender_ar", "employment_gender", "genders"]
)
@pytest.mark.parametrize("record", ["DECEMBER_SPELL_COLUMNS", "OtherWorker"])
def test_employment_gender_scan_has_one_exact_name(field: str, record: str) -> None:
    relative = "custodian/src/eii_custodian/worldgen/employment/stock.py"
    schema = Schema(
        str(REPO / relative),
        record,
        (field,),
        "python",
        _tokens(relative) + _tokens(record),
    )
    assert bool(_violations(schema, REPO)) == (
        field != "gender" or record != "DECEMBER_SPELL_COLUMNS"
    )


def _singular(word: str) -> str:
    """Return a small English singular of one field word."""
    if word == "sexes":
        return "sex"
    if word.endswith("ies") and len(word) > 3:
        return f"{word[:-3]}y"
    if word.endswith("ss"):
        return word
    if word.endswith("s"):
        return word[:-1]
    return word


def _judged_name(field: str) -> str:
    """Normalise a field and take off one closing _ar before judgement."""
    name = _normalised(field)
    if name.endswith("_ar") and name != "_ar":
        return name[: -len("_ar")]
    return name


def _denied_runs() -> dict[tuple[str, ...], str]:
    found: dict[tuple[str, ...], str] = {}
    for category, names in DENIED_FIELDS.items():
        for name in names:
            key = tuple(_singular(part) for part in _tokens(name))
            found[key] = category
    return found


DENIED_RUNS = _denied_runs()


def _denied_category(field: str) -> str | None:
    """Return the group of the longest denied run of singular words."""
    words = tuple(_singular(part) for part in _tokens(_judged_name(field)))
    best_length = 0
    best_category: str | None = None
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            category = DENIED_RUNS.get(words[start:end])
            length = end - start
            if category is not None and length > best_length:
                best_length = length
                best_category = category
    return best_category


def _admission_names(field: str) -> frozenset[str]:
    """Exact present names, and the same name with a closing _ar."""
    name = _normalised(field)
    names = {name}
    if name.endswith("_ar") and name != "_ar":
        names.add(name[: -len("_ar")])
    return frozenset(names)


def _field_admitted(
    field: str, allowed: frozenset[str], splits: tuple[str, ...]
) -> bool:
    names = _admission_names(field)
    if names & allowed:
        return True
    return any(
        names & SPLIT_ADMITTED_COLUMNS[split]
        for split in splits
        if split in SPLIT_ADMITTED_COLUMNS
    )


def _violations(schema: Schema, repository: Path) -> tuple[Violation, ...]:
    contexts = _contexts(schema.context)
    if not contexts:
        return ()
    allowed = _allowed(schema, contexts, repository)
    found: list[Violation] = []
    for field in schema.fields:
        category = _denied_category(field)
        if category is None or _field_admitted(field, allowed, schema.splits):
            continue
        found.append(Violation(schema.path, schema.name, field, category))
    return tuple(found)


def _statements(body: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
    """The statements of one scope, those inside its blocks included.

    A class or a function is given back whole: its body is a scope of its own.
    """
    for node in body:
        yield node
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt):
                yield from _statements([child])
            elif isinstance(child, ast.ExceptHandler | ast.match_case):
                yield from _statements(child.body)


def _class_fields(node: ast.ClassDef) -> tuple[str, ...]:
    return tuple(
        item.target.id
        for item in _statements(node.body)
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    )


def _literal_names(value: ast.expr) -> tuple[str, ...]:
    items = list(value.keys) if isinstance(value, ast.Dict) else None
    if items is None and isinstance(value, ast.List | ast.Tuple | ast.Set):
        items = list(value.elts)
    if not items:
        return ()
    if not all(
        isinstance(item, ast.Constant) and isinstance(item.value, str) for item in items
    ):
        return ()
    return tuple(str(item.value) for item in items if isinstance(item, ast.Constant))


def _column_collection(node: ast.stmt) -> tuple[str, tuple[str, ...]] | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
    elif isinstance(node, ast.AnnAssign):
        target = node.target
    else:
        return None
    if not isinstance(target, ast.Name) or node.value is None:
        return None
    if not COLUMN_COLLECTION_NAMES & set(_tokens(target.id)):
        return None
    names = _literal_names(node.value)
    return (target.id, names) if names else None


def _scope_schemas(
    body: Iterable[ast.stmt], owner: tuple[str, ...], in_function: bool
) -> Iterator[tuple[tuple[str, ...], tuple[str, ...]]]:
    """The qualified name and the fields of each record in one scope and below it.

    A list of names that is local to a function is not a declared record and is
    not judged; a class inside a function is.
    """
    for node in _statements(body):
        if not in_function and (collection := _column_collection(node)) is not None:
            yield (*owner, collection[0]), collection[1]
        if isinstance(node, ast.ClassDef):
            inner = (*owner, node.name)
            if fields := _class_fields(node):
                yield inner, fields
            yield from _scope_schemas(node.body, inner, in_function=False)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield from _scope_schemas(node.body, (*owner, node.name), in_function=True)


def _python_schemas(path: Path, base: tuple[str, ...]) -> tuple[Schema, ...]:
    """Every class and column list, under its qualified name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return tuple(
        Schema(
            str(path),
            ".".join(name),
            fields,
            "python",
            base + _tokens(".".join(name)),
        )
        for name, fields in _scope_schemas(tree.body, (), in_function=False)
    )


def _parenthesised(text: str, index: int) -> str | None:
    position = index
    while position < len(text) and text[position].isspace():
        position += 1
    if position >= len(text) or text[position] != "(":
        return None
    depth = 0
    for cursor in range(position, len(text)):
        if text[cursor] == "(":
            depth += 1
        elif text[cursor] == ")":
            depth -= 1
            if depth == 0:
                return text[position + 1 : cursor]
    return None


def _sql_columns(body: str) -> tuple[str, ...]:
    names: list[str] = []
    depth = 0
    current: list[str] = []
    parts: list[str] = []
    for character in body:
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        if character == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(character)
    parts.append("".join(current))
    for part in parts:
        head = part.strip().split(None, 1)
        if not head:
            continue
        name = head[0].strip('"`[]')
        if not name or not re.match(r"[A-Za-z_]", name):
            continue
        if name.lower() not in SQL_CONSTRAINTS:
            names.append(name)
    return tuple(names)


def _sql_schemas(path: Path, base: tuple[str, ...]) -> tuple[Schema, ...]:
    text = path.read_text(encoding="utf-8")
    tables: dict[str, list[str]] = {}
    order: list[str] = []
    for match in CREATE_TABLE.finditer(text):
        body = _parenthesised(text, match.end())
        if body is None:
            continue
        name = match.group(1)
        if name not in tables:
            tables[name] = []
            order.append(name)
        tables[name].extend(_sql_columns(body))
    return tuple(
        Schema(str(path), name, tuple(tables[name]), "sql", base + _tokens(name))
        for name in order
    )


def _yaml_schemas(
    path: Path,
) -> tuple[tuple[Schema, ...], tuple[tuple[str, str, str], ...]]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    rows = document.get("sources") if isinstance(document, dict) else None
    schemas: list[Schema] = []
    declarations: list[tuple[str, str, str]] = []
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict):
            continue
        key = str(row.get("key", ""))
        tables = tuple(str(item) for item in row.get("release_tables") or ())
        context = (
            _tokens(path.name)
            + _tokens(str(row.get("source_id", "")))
            + _tokens(key)
            + tuple(token for table in tables for token in _tokens(table))
        )
        columns = tuple(
            str(column.get("name", ""))
            for column in row.get("columns") or ()
            if isinstance(column, dict)
        )
        declared = tuple(name for name in ("sex", "age_code") if name in row)
        declarations.extend((str(path), key, name) for name in declared)
        splits = tuple(
            _normalised(str(item)) for item in row.get("public_splits") or ()
        )
        if columns or declared:
            schemas.append(
                Schema(str(path), key, columns + declared, "yaml", context, splits)
            )
    return tuple(schemas), tuple(declarations)


def _contract_subject(path: Path, root: Path) -> tuple[str, ...]:
    """Return the closed subject word of a JSON file under contracts."""
    if root.name != "contracts":
        return ()
    key = path.relative_to(root).parts[0]
    word = CONTRACT_SUBJECTS.get(key)
    if word is None:
        raise ValueError(f"unnamed JSON contract: {path}")
    return _tokens(word)


def _json_objects(node: Any) -> tuple[dict[str, Any], ...]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        found.append(node)
        for value in node.values():
            found.extend(_json_objects(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_json_objects(item))
    return tuple(found)


def _json_schemas(path: Path, base: tuple[str, ...], root: Path) -> tuple[Schema, ...]:
    extra = _contract_subject(path, root)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON contract is not valid JSON: {path}") from error
    if not isinstance(loaded, dict):
        raise ValueError(f"JSON contract top is not an object: {path}")
    found: list[Schema] = []
    for obj in _json_objects(loaded):
        properties = obj.get("properties")
        if not isinstance(properties, dict):
            continue
        fields = tuple(str(name) for name in properties)
        name = path.stem if not found else f"{path.stem}.{len(found)}"
        found.append(
            Schema(
                str(path),
                name,
                fields,
                "json",
                base + extra + _tokens(path.stem),
            )
        )
    return tuple(found)


def scan_tree(
    roots: tuple[Path, ...], registry: Path | None = None, repository: Path = REPO
) -> Scan:
    """Scan the given roots, and the registry when one is named."""
    schemas: list[Schema] = []
    declarations: tuple[tuple[str, str, str], ...] = ()
    for root in roots:
        base_root = Path(root)
        if not base_root.is_dir():
            raise ValueError(f"scan root is not a folder: {base_root}")
        for path in sorted(base_root.rglob("*")):
            if not path.is_file():
                continue
            base = _tokens(str(path.relative_to(base_root)))
            if path.suffix == ".py":
                schemas.extend(_python_schemas(path, base))
            elif path.suffix == ".sql":
                schemas.extend(_sql_schemas(path, base))
            elif path.suffix == ".json":
                schemas.extend(_json_schemas(path, base, base_root))
    if registry is not None:
        registry_path = Path(registry)
        if not registry_path.is_file():
            raise ValueError(f"named registry is not a file: {registry_path}")
        found, declarations = _yaml_schemas(registry_path)
        schemas.extend(found)
    violations = tuple(
        violation for schema in schemas for violation in _violations(schema, repository)
    )
    return Scan(tuple(schemas), violations, declarations)


def test_repository_schemas_carry_no_denied_field() -> None:
    """The real roots hold no denied field and no schema is silently skipped."""
    scan = scan_tree(SCAN_ROOTS, REGISTRY)
    assert scan.violations == ()
    assert scan.schemas
    assert any(schema.kind == "python" for schema in scan.schemas)
    json_files = tuple(sorted((REPO / "contracts").rglob("*.json")))
    assert len(json_files) == 13
    for path in json_files:
        assert any(
            schema.path == str(path) and schema.kind == "json"
            for schema in scan.schemas
        )


def test_worldpop_public_declarations_are_discovered() -> None:
    """The 40 per-file public sex and age declarations are seen and allowed."""
    scan = scan_tree(SCAN_ROOTS, REGISTRY)
    declarations = scan.worldpop_declarations
    assert len({key for _, key, _ in declarations}) == WORLDPOP_FILES
    assert len(declarations) == 2 * WORLDPOP_FILES
    assert {field for _, _, field in declarations} == {"sex", "age_code"}
    assert {path for path, _, _ in declarations} == {str(REGISTRY)}
    grids = [
        schema for schema in scan.schemas if "worldpop" in _contexts(schema.context)
    ]
    assert len(grids) == WORLDPOP_FILES
    assert {schema.fields for schema in grids} == {("sex", "age_code")}
    assert scan.violations == ()


def test_a_file_without_schemas_yields_no_schema(tmp_path: Path) -> None:
    """A file holding no schema is not counted as a passing schema."""
    (tmp_path / "worker_notes.py").write_text("VALUE = 1\n", encoding="utf-8")
    scan = scan_tree((tmp_path,))
    assert scan.schemas == ()
    assert scan.violations == ()


@pytest.mark.parametrize("subject", ["worker", "residence", "company"])
@pytest.mark.parametrize(
    ("field", "category"),
    [
        ("sex", "sex"),
        ("gender", "sex"),
        ("nationality_group", "nationality"),
        ("citizenship", "nationality"),
        ("ethnicity", "ethnicity"),
        ("religion", "religion"),
        ("language", "language"),
        ("age_band", "age"),
        ("age_code", "age"),
    ],
)
def test_source_record_denied_field_fails(
    tmp_path: Path, subject: str, field: str, category: str
) -> None:
    """Every denied category on a worker, residence or company record fails."""
    path = tmp_path / f"{subject}_records.py"
    path.write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        f"class {subject.title()}Record:\n"
        "    record_key: str\n"
        f"    {field}: str\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [
        (item.path, item.schema, item.field, item.category) for item in scan.violations
    ] == [(str(path), f"{subject.title()}Record", field, category)]


PLANTED_FAILURES = (
    (
        "protected_pay.sql",
        "CREATE TABLE protected_worker_pay (worker_id text NOT NULL, pay_band text"
        " NOT NULL, nationality_group text, PRIMARY KEY (worker_id, pay_band));",
        (("protected_worker_pay", "nationality_group", "nationality"),),
    ),
    (
        "worldgen_output.py",
        "from dataclasses import dataclass\n\n\n@dataclass(frozen=True)\n"
        "class GeneratorOutput:\n    record_key: str\n    gender: str\n",
        (("GeneratorOutput", "gender", "sex"),),
    ),
    (
        "generator_output.sql",
        "CREATE TABLE generator_output (record_key text NOT NULL, age_band text);",
        (("generator_output", "age_band", "age"),),
    ),
    (
        "protected_presence.sql",
        "CREATE TABLE protected_presence_count (unit_id text, gender text);",
        (("protected_presence_count", "gender", "sex"),),
    ),
    (
        "movement_unsplit.sql",
        "CREATE TABLE presence_count (unit_id text, gender text);"
        " CREATE TABLE flow_hourly (origin_unit_id text, age_band text);",
        (
            ("presence_count", "gender", "sex"),
            ("flow_hourly", "age_band", "age"),
        ),
    ),
    (
        "employment_wrong_split.sql",
        "CREATE TABLE employment_spell (spell_key text, sex text);"
        " CREATE TABLE establishment (establishment_key text, nationality_group text);",
        (
            ("employment_spell", "sex", "sex"),
            ("establishment", "nationality_group", "nationality"),
        ),
    ),
    (
        "movement_person.sql",
        "CREATE TABLE movement_person (person_id text, sex text,"
        " nationality_group text);",
        (
            ("movement_person", "sex", "sex"),
            ("movement_person", "nationality_group", "nationality"),
        ),
    ),
    (
        "movement_inputs_with_a_key.py",
        "class PresenceRequest:\n    person_id: str\n    nationality: str\n"
        "class CheckedInputs:\n    nationality: str\n    gender: str\n"
        "class MovementRequest:\n    nationality: str\n",
        (
            ("PresenceRequest", "nationality", "nationality"),
            ("CheckedInputs", "nationality", "nationality"),
            ("CheckedInputs", "gender", "sex"),
            ("MovementRequest", "nationality", "nationality"),
        ),
    ),
    (
        "generator_checked_inputs.py",
        "class CheckedInputs:\n    nationality: str\n",
        (("CheckedInputs", "nationality", "nationality"),),
    ),
    (
        "protected_employment_spell.sql",
        "CREATE TABLE protected_employment_spell (spell_key text, nationality_group text);",
        (("protected_employment_spell", "nationality_group", "nationality"),),
    ),
    (
        "company_profile.py",
        "class CompanyProfile:\n    establishment_nationality: str\n",
        (("CompanyProfile", "establishment_nationality", "nationality"),),
    ),
)


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    PLANTED_FAILURES,
    ids=[case[0] for case in PLANTED_FAILURES],
)
def test_planted_schema_fails_with_its_path_and_field(
    tmp_path: Path,
    name: str,
    text: str,
    expected: tuple[tuple[str, str, str], ...],
) -> None:
    """A derived, generator, deceptive or person-level schema fails closed."""
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,))
    assert [
        (item.path, item.schema, item.field, item.category) for item in scan.violations
    ] == [(str(path), schema, field, category) for schema, field, category in expected]


def _movement_scan(
    tmp_path: Path, file: str, text: str, above: tuple[str, ...] = ()
) -> list[tuple[str, str]]:
    folder = tmp_path.joinpath(*above, *MOVEMENT_FOLDER)
    folder.mkdir(parents=True)
    (folder / file).write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,), repository=tmp_path)
    return [(item.schema, item.field) for item in scan.violations]


@pytest.mark.parametrize(
    ("file", "name", "refused"),
    [
        ("inputs.py", "CheckedInputs", False),
        ("models.py", "PresenceRequest", False),
        ("models.py", "CheckedInputs", True),
        ("inputs.py", "PresenceRequest", True),
        ("cube.py", "CheckedInputs", True),
        ("cube.py", "PresenceRequest", True),
        ("inputs.py", "OtherInputs", True),
    ],
)
def test_the_two_movement_inputs_are_admitted_in_their_own_files_only(
    tmp_path: Path, file: str, name: str, refused: bool
) -> None:
    found = _movement_scan(tmp_path, file, f"class {name}:\n    nationality: str\n")
    assert found == ([(name, "nationality")] if refused else [])


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("gender: str", ["gender"]),
        ("citizenship: str", ["citizenship"]),
        ("person_id: str", ["nationality"]),
    ],
)
def test_a_movement_input_takes_no_further_field(
    tmp_path: Path, line: str, found: list[str]
) -> None:
    text = f"class CheckedInputs:\n    nationality: str\n    {line}\n"
    assert _movement_scan(tmp_path, "inputs.py", text) == [
        ("CheckedInputs", field) for field in found
    ]


def test_a_copy_of_the_movement_folders_is_not_admitted(tmp_path: Path) -> None:
    """The same last folders below the product's own source folder."""
    text = "class CheckedInputs:\n    nationality: str\n"
    found = _movement_scan(tmp_path, "inputs.py", text, above=("product", "src"))
    assert found == [("CheckedInputs", "nationality")]


@pytest.mark.parametrize(
    "field", ["nationality_", "Nationality", "_nationality", "nationality_ar"]
)
def test_another_spelling_of_an_admitted_movement_field_is_refused(
    tmp_path: Path, field: str
) -> None:
    text = f"class CheckedInputs:\n    ages: str\n    {field}: str\n"
    assert _movement_scan(tmp_path, "inputs.py", text) == [("CheckedInputs", field)]


def test_each_admitted_movement_field_exists_in_its_class() -> None:
    for (file, name), admitted in MOVEMENT_INPUTS.items():
        schemas = _python_schemas(REPO.joinpath(*file), ())
        fields = [schema.fields for schema in schemas if schema.name == name]
        assert len(fields) == 1
        assert admitted <= set(fields[0])


def _calibration_scan(
    tmp_path: Path, file: str, text: str, above: tuple[str, ...] = ()
) -> list[tuple[str, str]]:
    folder = tmp_path.joinpath(*above, *CALIBRATION_FOLDER)
    folder.mkdir(parents=True)
    (folder / file).write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,), repository=tmp_path)
    return [(item.schema, item.field) for item in scan.violations]


CALIBRATION_NAMES = (
    ("further.py", "FurtherInputs", "nationality"),
    ("further.py", "FurtherInputs", "gender"),
    ("selection.py", "Selection", "gender_draw"),
    ("fit.py", "FitPlan", "employment_gender"),
    ("fit.py", "FitPlan", "nationality_draw"),
    ("fit.py", "FitInputs", "nationality_draw"),
    ("fit.py", "SourcePolicy", "subdivide_nationality"),
    ("fit.py", "SourcePolicy", "public_sex_worker_anchor"),
)


@pytest.mark.parametrize("field", sorted({field for _, _, field in CALIBRATION_NAMES}))
@pytest.mark.parametrize(
    "name", [*sorted({name for _, name, _ in CALIBRATION_NAMES}), "OtherInputs"]
)
@pytest.mark.parametrize("file", ["further.py", "selection.py", "fit.py", "values.py"])
def test_each_calibration_name_is_admitted_in_its_own_file_and_class_only(
    tmp_path: Path, file: str, name: str, field: str
) -> None:
    found = _calibration_scan(tmp_path, file, f"class {name}:\n    {field}: str\n")
    admitted = (file, name, field) in CALIBRATION_NAMES
    assert found == ([] if admitted else [(name, field)])


@pytest.mark.parametrize(("file", "name", "field"), CALIBRATION_NAMES)
@pytest.mark.parametrize(
    ("line", "refused"),
    [
        ("sex: str", "sex"),
        ("citizenship: str", "citizenship"),
        ("nationality_group: str", "nationality_group"),
        ("age_band: str", "age_band"),
        ("person_id: str", None),
        ("company_id: str", None),
    ],
)
def test_a_calibration_input_takes_no_further_field(
    tmp_path: Path, file: str, name: str, field: str, line: str, refused: str | None
) -> None:
    """Another denied field is refused; beside a joining key the named one is too."""
    text = f"class {name}:\n    {field}: str\n    {line}\n"
    assert _calibration_scan(tmp_path, file, text) == [(name, refused or field)]


@pytest.mark.parametrize(("file", "name", "field"), CALIBRATION_NAMES)
def test_a_copy_of_the_calibration_folder_is_not_admitted(
    tmp_path: Path, file: str, name: str, field: str
) -> None:
    text = f"class {name}:\n    {field}: str\n"
    found = _calibration_scan(tmp_path, file, text, above=("product", "src"))
    assert found == [(name, field)]


@pytest.mark.parametrize(("file", "name", "field"), CALIBRATION_NAMES)
@pytest.mark.parametrize("form", ["{}_", "_{}", "{}_ar", "{}s", "{}_code"])
def test_another_spelling_of_an_admitted_calibration_field_is_refused(
    tmp_path: Path, file: str, name: str, field: str, form: str
) -> None:
    other = form.format(field)
    text = f"class {name}:\n    reports: str\n    {other}: str\n"
    assert _calibration_scan(tmp_path, file, text) == [(name, other)]


def test_the_calibration_inputs_hold_whole_tables_and_a_state() -> None:
    """Each admitted name stands in its class and holds no value of a person."""
    found = {}
    for (file, name), admitted in CALIBRATION_INPUTS.items():
        for node in ast.parse(REPO.joinpath(*file).read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.ClassDef) or node.name != name:
                continue
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(
                    item.target, ast.Name
                ):
                    if item.target.id in admitted:
                        found[name, item.target.id] = ast.unparse(item.annotation)
    assert found == {
        ("FurtherInputs", "nationality"): "FurtherTable",
        ("FurtherInputs", "gender"): "GenderState",
        ("Selection", "gender_draw"): "str",
        ("FitPlan", "employment_gender"): "EmploymentGenderSpec | None",
        ("FitPlan", "nationality_draw"): "NationalityDrawDeclaration | None",
        ("FitInputs", "nationality_draw"): "NationalityDrawDeclaration | None",
        ("SourcePolicy", "subdivide_nationality"): "bool",
        ("SourcePolicy", "public_sex_worker_anchor"): "bool",
    }


@pytest.mark.parametrize(
    ("switch", "code"),
    [
        ("subdivide_nationality", "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"),
        ("public_sex_worker_anchor", "PUBLIC_SEX_JOIN_FORBIDDEN"),
    ],
)
def test_the_two_switches_of_the_source_policy_only_refuse(
    switch: str, code: str
) -> None:
    from eii_custodian.worldgen.calibration import fit

    fit.check_source_policy(fit.SourcePolicy())
    with pytest.raises(fit.CalibrationFitError) as refused:
        fit.check_source_policy(fit.SourcePolicy(**{switch: True}))
    assert str(refused.value) == code


# Each place inside a file where a class can stand: the lines above it, how deep it
# is indented, and the qualified name that the scan gives it.
INNER_PLACES = (
    ("class Outer:\n", 1, "Outer.{}"),
    ("class Outer:\n    class Middle:\n", 2, "Outer.Middle.{}"),
    ("def build():\n", 1, "build.{}"),
    ("async def build():\n", 1, "build.{}"),
    ("class Outer:\n    def build(self):\n", 2, "Outer.build.{}"),
    ("def build():\n    if True:\n", 2, "build.{}"),
)


def _indented(above: str, depth: int, text: str) -> str:
    return above + "".join(f"{'    ' * depth}{line}\n" for line in text.splitlines())


@pytest.mark.parametrize(("above", "depth", "qualified"), INNER_PLACES)
@pytest.mark.parametrize(("file", "name", "field"), CALIBRATION_NAMES)
def test_an_inner_class_takes_no_admission_from_its_name(
    tmp_path: Path,
    file: str,
    name: str,
    field: str,
    above: str,
    depth: int,
    qualified: str,
) -> None:
    """The admitted class stands beside it and stays admitted."""
    text = f"class {name}:\n    {field}: str\n"
    inner = _indented(above, depth, text)
    found = _calibration_scan(tmp_path, file, text + inner)
    assert found == [(qualified.format(name), field)]


@pytest.mark.parametrize(
    ("above", "below"),
    [
        ("if True:\n", ""),
        ("if False:\n    pass\nelse:\n", ""),
        ("try:\n", "finally:\n    pass\n"),
        ("try:\n    pass\nexcept ValueError:\n", ""),
        ("try:\n    pass\nfinally:\n", ""),
        ("with open('x') as held:\n", ""),
        ("for one in ():\n", ""),
        ("while False:\n", ""),
        ("match 1:\n  case _:\n", ""),
    ],
)
@pytest.mark.parametrize(
    "text",
    [
        "class Worker:\n    gender: str\n",
        "Worker_COLUMNS = ('gender',)\n",
        "Worker_COLUMNS: tuple[str, ...] = ('gender',)\n",
    ],
)
def test_a_record_inside_a_block_is_judged(
    tmp_path: Path, above: str, below: str, text: str
) -> None:
    source = _indented(above, 1, text) + below
    found = _calibration_scan(tmp_path, "values.py", source)
    assert [field for _, field in found] == ["gender"]


def test_a_field_inside_a_block_of_its_class_is_judged(tmp_path: Path) -> None:
    text = "class Worker:\n    code: str\n    if True:\n        gender: str\n"
    assert _calibration_scan(tmp_path, "values.py", text) == [("Worker", "gender")]


@pytest.mark.parametrize("owner", ["", "Outer"])
def test_an_annotated_column_list_is_judged(tmp_path: Path, owner: str) -> None:
    line = 'WORKER_COLUMNS: tuple[str, ...] = ("code", "gender")'
    text = f"class {owner}:\n    {line}\n" if owner else f"{line}\n"
    name = f"{owner}.WORKER_COLUMNS" if owner else "WORKER_COLUMNS"
    assert _calibration_scan(tmp_path, "values.py", text) == [(name, "gender")]


def _step_scan(
    tmp_path: Path, file: str, text: str, above: tuple[str, ...] = ()
) -> list[tuple[str, str]]:
    path = tmp_path.joinpath(*above, *WORLDGEN_FOLDER, *file.split("/"))
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,), repository=tmp_path)
    return [(item.schema, item.field) for item in scan.violations]


STEP_FIELDS = ("gender", "gender_declaration")


@pytest.mark.parametrize("field", STEP_FIELDS)
@pytest.mark.parametrize("name", ["StepInputs", "StepResult", "InventedInputs"])
@pytest.mark.parametrize(
    "file", ["run_steps.py", "invented_run.py", "employment/run_steps.py"]
)
def test_the_inputs_of_the_steps_are_admitted_in_their_own_file_and_class_only(
    tmp_path: Path, file: str, name: str, field: str
) -> None:
    found = _step_scan(tmp_path, file, f"class {name}:\n    {field}: str\n")
    admitted = (file, name) == ("run_steps.py", "StepInputs")
    assert found == ([] if admitted else [(name, field)])


@pytest.mark.parametrize("field", STEP_FIELDS)
@pytest.mark.parametrize(
    ("line", "refused"),
    [
        ("sex: str", "sex"),
        ("nationality: str", "nationality"),
        ("age_band: str", "age_band"),
        ("person_id: str", None),
        ("company_id: str", None),
    ],
)
def test_the_inputs_of_the_steps_take_no_further_field(
    tmp_path: Path, field: str, line: str, refused: str | None
) -> None:
    """Another denied field is refused; beside a joining key the named one is too."""
    text = f"class StepInputs:\n    {field}: str\n    {line}\n"
    found = _step_scan(tmp_path, "run_steps.py", text)
    assert found == [("StepInputs", refused or field)]


@pytest.mark.parametrize("field", STEP_FIELDS)
@pytest.mark.parametrize("form", ["{}_", "_{}", "{}s", "{}_code"])
def test_another_spelling_of_a_field_of_the_steps_is_refused(
    tmp_path: Path, field: str, form: str
) -> None:
    other = form.format(field)
    text = f"class StepInputs:\n    seed: str\n    {other}: str\n"
    assert _step_scan(tmp_path, "run_steps.py", text) == [("StepInputs", other)]


@pytest.mark.parametrize("field", STEP_FIELDS)
def test_a_copy_of_the_steps_is_not_admitted(tmp_path: Path, field: str) -> None:
    text = f"class StepInputs:\n    {field}: str\n"
    found = _step_scan(tmp_path, "run_steps.py", text, above=("product", "src"))
    assert found == [("StepInputs", field)]


def test_the_inputs_of_the_steps_hold_a_state_and_a_declaration() -> None:
    """The two names stand in the class, whole, and hold no value of a person."""
    assert len(STEP_INPUTS) == 1
    (((file, name), admitted),) = STEP_INPUTS.items()
    (found,) = (
        node
        for node in ast.parse(REPO.joinpath(*file).read_text(encoding="utf-8")).body
        if isinstance(node, ast.ClassDef) and node.name == name
    )
    held = {
        item.target.id: ast.unparse(item.annotation)
        for item in found.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    }
    assert {field: held.get(field) for field in admitted} == {
        "gender": "GenderState",
        "gender_declaration": "GenderDeclaration | None",
    }


SWAP_FILES = tuple(sorted(SWAP_INPUTS))
SWAP_FIELD = "nationality_groups"


def _swap_scan(
    tmp_path: Path, file: tuple[str, ...], text: str
) -> list[tuple[str, str]]:
    path = tmp_path.joinpath(*file)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,), repository=tmp_path)
    return [(item.schema, item.field) for item in scan.violations]


def test_the_swap_inputs_are_four_word_lists_and_nothing_else() -> None:
    """Each entry is one class with one field, and its type is a list of words."""
    found = {}
    for (file, name), admitted in SWAP_INPUTS.items():
        for node in ast.parse(REPO.joinpath(*file).read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.ClassDef) or node.name != name:
                continue
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(
                    item.target, ast.Name
                ):
                    if item.target.id in admitted:
                        key = ("/".join(file[3:]), name, item.target.id)
                        found[key] = ast.unparse(item.annotation)
    assert found == {
        ("mobility/swap.py", "SwapRequest", SWAP_FIELD): "tuple[str, ...]",
        (
            "worldgen/adapters/employment_swap.py",
            "EmploymentSwapRequest",
            SWAP_FIELD,
        ): "NationalityList",
        (
            "worldgen/adapters/residence_swap.py",
            "SwapRequest",
            SWAP_FIELD,
        ): "NationalityList",
        (
            "worldgen/adapters/wage_swap.py",
            "WageSwapRequest",
            SWAP_FIELD,
        ): "NationalityList",
    }
    assert sum(len(admitted) for admitted in SWAP_INPUTS.values()) == 4


@pytest.mark.parametrize(("file", "name"), SWAP_FILES)
def test_a_swap_request_is_admitted_in_its_own_file_and_class_only(
    tmp_path: Path, file: tuple[str, ...], name: str
) -> None:
    text = f"class {name}:\n    output: str\n    {SWAP_FIELD}: str\n"
    assert _swap_scan(tmp_path / "own", file, text) == []
    refused = [(name, SWAP_FIELD)]
    beside = (*file[:-1], "other_swap.py")
    assert _swap_scan(tmp_path / "beside", beside, text) == refused
    assert _swap_scan(tmp_path / "copy", ("product", "src", *file), text) == refused
    other = text.replace(name, "OtherRequest")
    assert _swap_scan(tmp_path / "class", file, other) == [("OtherRequest", SWAP_FIELD)]


@pytest.mark.parametrize(("file", "name"), SWAP_FILES)
@pytest.mark.parametrize(
    "line", ["nationality", "nationality_group", "gender", "sex", "age_band"]
)
def test_a_swap_request_takes_no_second_denied_field(
    tmp_path: Path, file: tuple[str, ...], name: str, line: str
) -> None:
    text = f"class {name}:\n    {SWAP_FIELD}: str\n    {line}: str\n"
    assert _swap_scan(tmp_path, file, text) == [(name, line)]


@pytest.mark.parametrize(("file", "name"), SWAP_FILES)
@pytest.mark.parametrize(
    "line", ["person_id", "worker_id", "resident_id", "person_name", "company_id"]
)
def test_a_swap_request_with_a_field_of_one_record_is_refused(
    tmp_path: Path, file: tuple[str, ...], name: str, line: str
) -> None:
    text = f"class {name}:\n    {SWAP_FIELD}: str\n    {line}: str\n"
    assert _swap_scan(tmp_path, file, text) == [(name, SWAP_FIELD)]


@pytest.mark.parametrize(("file", "name"), SWAP_FILES)
@pytest.mark.parametrize("form", ["{}_", "_{}", "{}_ar", "{}_code"])
def test_another_spelling_of_the_swap_field_is_refused(
    tmp_path: Path, file: tuple[str, ...], name: str, form: str
) -> None:
    other = form.format(SWAP_FIELD)
    text = f"class {name}:\n    output: str\n    {other}: str\n"
    assert _swap_scan(tmp_path, file, text) == [(name, other)]


@pytest.mark.parametrize(("file", "name"), SWAP_FILES)
def test_a_removed_swap_entry_turns_the_real_tree_red(
    monkeypatch: pytest.MonkeyPatch, file: tuple[str, ...], name: str
) -> None:
    monkeypatch.delitem(SWAP_INPUTS, (file, name))
    scan = scan_tree(SCAN_ROOTS, REGISTRY)
    assert [(item.path, item.schema, item.field) for item in scan.violations] == [
        (str(REPO.joinpath(*file)), name, SWAP_FIELD)
    ]


def _text_of(name: str, fields: list[str]) -> str:
    """One record of the given name in the grammar that its name shows."""
    if name.isupper():
        return f"{name} = {tuple(fields)!r}\n"
    return f"class {name}:\n" + "".join(f"    {field}: str\n" for field in fields)


PYTHON_RECORDS = [key for key in RECORD_FIELDS if key[0][-1].endswith(".py")]
# Names that opened a permission by a word in them until the read of this scan.
GRANTING_WORDS = (
    ("EmploymentSpell", "nationality_group"),
    ("ReleasedProtectedEmployment", "nationality_group"),
    ("Establishment", "establishment_nationality"),
    ("RegisterCompany", "establishment_nationality"),
    ("WorldpopAgesex", "sex"),
    ("WorldpopAgesex", "age_code"),
    ("PresenceSplit", "gender"),
    ("FlowSplit", "nationality_group"),
)


def _scan_text(tmp_path: Path, file: tuple[str, ...], text: str) -> list[str]:
    path = tmp_path.joinpath(*file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    scan = scan_tree((tmp_path,), repository=tmp_path)
    return [f"{item.schema}:{item.field}" for item in scan.violations]


@pytest.mark.parametrize(("file", "name"), PYTHON_RECORDS)
def test_a_record_is_admitted_by_its_whole_path_and_name_alone(
    tmp_path: Path, file: tuple[str, ...], name: str
) -> None:
    fields = sorted(RECORD_FIELDS[file, name])
    text = _text_of(name, fields)
    assert _scan_text(tmp_path / "right", file, text) == []
    refused = [f"{name}:{field}" for field in fields]
    copy = ("product", "src", *file)
    assert _scan_text(tmp_path / "copy", copy, text) == refused
    beside = (*file[:-1], f"other_{file[-1]}")
    assert _scan_text(tmp_path / "beside", beside, text) == refused
    other = f"OTHER_{name}" if name.isupper() else f"Other{name}"
    assert _scan_text(tmp_path / "name", file, _text_of(other, fields)) == [
        f"{other}:{field}" for field in fields
    ]
    further = _scan_text(tmp_path / "more", file, _text_of(name, [*fields, "sex"]))
    assert further == [f"{name}:sex"]


@pytest.mark.parametrize("above", ["class {}:\n", "def {}():\n", "async def {}():\n"])
@pytest.mark.parametrize(("owner", "field"), GRANTING_WORDS)
def test_the_name_of_an_owner_opens_nothing(
    tmp_path: Path, above: str, owner: str, field: str
) -> None:
    """The two renames of the read, and every other word that once opened a field."""
    inner = _indented(above.format(owner), 1, f"class Worker:\n    {field}: str\n")
    file = ("custodian", "src", "worker.py")
    assert _scan_text(tmp_path, file, inner) == [f"{owner}.Worker:{field}"]


@pytest.mark.parametrize("above", ["class Outer:\n", "def build():\n"])
@pytest.mark.parametrize(("file", "name"), PYTHON_RECORDS)
def test_an_admitted_record_inside_another_scope_is_refused(
    tmp_path: Path, above: str, file: tuple[str, ...], name: str
) -> None:
    fields = sorted(RECORD_FIELDS[file, name])
    found = _scan_text(tmp_path, file, _indented(above, 1, _text_of(name, fields)))
    # A list local to a function is no declared record; a class there is one.
    local = name.isupper() and above.startswith("def")
    owner = above.split()[1].split("(")[0].rstrip(":")
    assert found == ([] if local else [f"{owner}.{name}:{field}" for field in fields])


@pytest.mark.parametrize("above", ["class {}:\n", "def {}():\n"])
@pytest.mark.parametrize("owner", ["Worker", "Resident", "Company", "Visitor"])
def test_the_name_of_an_owner_still_flags(
    tmp_path: Path, above: str, owner: str
) -> None:
    """Neither the file nor the inner name says what the record is about."""
    inner = _indented(above.format(owner), 1, "class Row:\n    gender: str\n")
    assert _scan_text(tmp_path, ("tools.py",), inner) == [f"{owner}.Row:gender"]


def test_two_names_do_not_join_into_an_admitted_one(tmp_path: Path) -> None:
    text = "class presence:\n    class split:\n        gender: str\n"
    file = ("custodian", "src", "mobility.py")
    assert _scan_text(tmp_path, file, text) == ["presence.split:gender"]


@pytest.mark.parametrize("folder", ["employment/spell", "worldpop", "establishment"])
@pytest.mark.parametrize(("name", "field"), GRANTING_WORDS)
def test_a_word_in_a_path_or_a_name_opens_nothing(
    tmp_path: Path, folder: str, name: str, field: str
) -> None:
    file = ("custodian", "src", *folder.split("/"), "records.py")
    found = _scan_text(tmp_path, file, _text_of(name, [field]))
    assert found == [f"{name}:{field}"]


@pytest.mark.parametrize(
    ("table", "field"),
    [
        ("presence_split_hourly", "gender"),
        ("od_split_hourly", "age_band"),
        ("presence_split", "gender"),
        ("flow_split", "nationality_group"),
        ("establishment", "establishment_nationality"),
        ("protected_employment_released", "nationality_group"),
        ("protected_establishment_released", "establishment_nationality"),
    ],
)
def test_a_table_needs_its_own_entry(tmp_path: Path, table: str, field: str) -> None:
    """No such table stands in the scanned folders today. The piece that brings one
    names it in RECORD_FIELDS with its whole path."""
    text = f"CREATE TABLE {table} (unit_id text, {field} text);"
    file = ("product", "src", "tables.sql")
    assert _scan_text(tmp_path, file, text) == [f"{table}:{field}"]


def test_every_record_entry_is_used_by_the_real_tree() -> None:
    """No entry waits unused, and each named field stands in its record."""
    scan = scan_tree(SCAN_ROOTS, REGISTRY)
    held = {
        (Path(schema.path).relative_to(REPO).parts, schema.name): set(schema.fields)
        for schema in scan.schemas
    }
    for key, admitted in RECORD_FIELDS.items():
        assert admitted <= held[key], key
    assert len(RECORD_FIELDS) == 5 + WORLDPOP_FILES


def test_a_removed_record_entry_turns_the_real_tree_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key in [key for key in RECORD_FIELDS if "worldpop" not in key[1]]:
        with monkeypatch.context() as patch:
            admitted = RECORD_FIELDS[key]
            patch.delitem(RECORD_FIELDS, key)
            scan = scan_tree(SCAN_ROOTS, REGISTRY)
            found = {(item.path, item.schema, item.field) for item in scan.violations}
            path = str(REPO.joinpath(*key[0]))
            assert found == {(path, key[1], field) for field in admitted}


def test_scan_refuses_a_root_that_is_not_a_folder(tmp_path: Path) -> None:
    """A missing scan root is refused instead of scanning nothing."""
    missing = tmp_path / "absent-root"
    with pytest.raises(ValueError) as caught:
        scan_tree((missing,))
    assert str(caught.value) == f"scan root is not a folder: {missing}"


def test_public_splits_allow_only_the_named_column(tmp_path: Path) -> None:
    """A public split allows the columns its name admits, and no other column."""
    bare = tmp_path / "bare.yaml"
    bare.write_text(
        "sources:\n"
        "  - key: invented-employees-bare\n"
        "    source_id: invented_employees\n"
        "    columns:\n"
        "      - name: nationality\n"
        "        type: string\n",
        encoding="utf-8",
    )
    shifted = tmp_path / "shifted.yaml"
    shifted.write_text(
        "sources:\n"
        "  - key: invented-employees-shifted\n"
        "    source_id: invented_employees\n"
        "    public_splits:\n"
        "      - nationality\n"
        "    columns:\n"
        "      - name: nationality_code\n"
        "        type: string\n",
        encoding="utf-8",
    )
    sex_word = tmp_path / "sex-word.yaml"
    sex_word.write_text(
        "sources:\n"
        "  - key: invented-employees-sex-word\n"
        "    source_id: invented_employees\n"
        "    public_splits:\n"
        "      - sex\n"
        "    columns:\n"
        "      - name: gender\n"
        "        type: string\n",
        encoding="utf-8",
    )
    nationality_only = tmp_path / "nationality-only.yaml"
    nationality_only.write_text(
        "sources:\n"
        "  - key: invented-employees-nationality-only\n"
        "    source_id: invented_employees\n"
        "    public_splits:\n"
        "      - nationality\n"
        "    columns:\n"
        "      - name: gender\n"
        "        type: string\n",
        encoding="utf-8",
    )
    bare_scan = scan_tree((tmp_path,), bare)
    shifted_scan = scan_tree((tmp_path,), shifted)
    sex_word_scan = scan_tree((tmp_path,), sex_word)
    nationality_only_scan = scan_tree((tmp_path,), nationality_only)
    assert [
        (item.schema, item.field, item.category) for item in bare_scan.violations
    ] == [("invented-employees-bare", "nationality", "nationality")]
    assert [
        (item.schema, item.field, item.category) for item in shifted_scan.violations
    ] == [("invented-employees-shifted", "nationality_code", "nationality")]
    assert [
        (item.schema, item.field, item.category) for item in sex_word_scan.violations
    ] == []
    assert [
        (item.schema, item.field, item.category)
        for item in nationality_only_scan.violations
    ] == [("invented-employees-nationality-only", "gender", "sex")]


def test_scan_refuses_a_named_registry_that_is_not_a_file(tmp_path: Path) -> None:
    """A named registry that is not a file is refused."""
    (tmp_path / "notes.py").write_text("VALUE = 1\n", encoding="utf-8")
    missing = tmp_path / "absent-registry.yaml"
    with pytest.raises(ValueError) as caught:
        scan_tree((tmp_path,), missing)
    assert str(caught.value) == f"named registry is not a file: {missing}"


def test_register_company_nationality_group_declaration_still_fails(
    tmp_path: Path,
) -> None:
    """L-1304: input-only columns never exempt a company registry schema."""
    registry = tmp_path / "registry.yaml"
    registry.write_text(
        "sources:\n  - key: biz_register\n    source_id: biz_register\n"
        "    release_tables: [pub_register_company]\n"
        "    public_splits: [nationality]\n"
        "    columns:\n      - {name: nationality_group, type: string}\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,), registry)
    assert [(v.schema, v.field, v.category) for v in scan.violations] == [
        ("biz_register", "nationality_group", "nationality")
    ]


def _copy_contracts(tmp_path: Path) -> Path:
    dest = tmp_path / "contracts"
    shutil.copytree(REPO / "contracts", dest)
    return dest


def _plant_property(path: Path, field: str) -> None:
    document = json.loads(path.read_text(encoding="utf-8"))
    properties = document["properties"]
    assert isinstance(properties, dict)
    properties[field] = {"type": "string"}
    path.write_text(json.dumps(document), encoding="utf-8")


def test_every_json_contract_is_read() -> None:
    """Every JSON contract is read, and each file yields at least one schema."""
    scan = scan_tree(SCAN_ROOTS, REGISTRY)
    json_files = tuple(sorted((REPO / "contracts").rglob("*.json")))
    assert len(json_files) == 13
    found = {schema.path for schema in scan.schemas if schema.kind == "json"}
    assert found >= {str(path) for path in json_files}
    for path in json_files:
        assert any(
            schema.path == str(path) and schema.kind == "json" and schema.fields
            for schema in scan.schemas
        )


PLANTED_CONTRACT_FIELDS = (
    ("wages.v1/salary_record.schema.json", "gender", "sex"),
    ("residence.v1/residence.schema.json", "age", "age"),
    ("business_register.v1/establishment.schema.json", "nationality", "nationality"),
    ("employment.v1/employment_spell.schema.json", "sex", "sex"),
    ("mobility.v1/presence_hourly.schema.json", "gender", "sex"),
    ("business_register.v1/legal_entity.schema.json", "religion", "religion"),
    ("wages.v1/salary_file.schema.json", "gender", "sex"),
    (
        "business_register.v1/establishment_activity.schema.json",
        "nationality_group",
        "nationality",
    ),
)


# The families of the worker, residence and company records (TST-208).
RECORD_FAMILIES = (
    "business_register.v1",
    "employment.v1",
    "residence.v1",
    "wages.v1",
)


def _families(contracts: Path) -> set[str]:
    """The first folder of every JSON contract that stands in a folder."""
    return {
        path.relative_to(contracts).parts[0]
        for path in contracts.rglob("*.json")
        if path.parent != contracts
    }


def _holes(
    contracts: Path, planted: Iterable[tuple[str, str, str]]
) -> tuple[list[str], list[str], list[str]]:
    """Contracts without a planted field, planted paths without one, and repeats."""
    there = {
        path.relative_to(contracts).as_posix()
        for family in RECORD_FAMILIES
        for path in (contracts / family).rglob("*.json")
    }
    named = [
        relative
        for relative, _field, _category in planted
        if relative.split("/", 1)[0] in RECORD_FAMILIES
    ]
    repeated = {relative for relative in named if named.count(relative) > 1}
    return sorted(there - set(named)), sorted(set(named) - there), sorted(repeated)


def test_every_contract_of_a_record_has_a_planted_field() -> None:
    """No worker, residence or company contract is missing from the planted cases."""
    contracts = REPO / "contracts"
    assert _families(contracts) - {"mobility.v1", "release.v1"} == set(RECORD_FAMILIES)
    missing, unexpected, repeated = _holes(contracts, PLANTED_CONTRACT_FIELDS)
    assert missing == []
    assert unexpected == []
    assert repeated == []


def test_a_hole_is_seen_when_the_number_of_cases_stays_the_same(tmp_path: Path) -> None:
    """One case taken out and another one twice: the number hides it, the names not."""
    root = _copy_contracts(tmp_path)
    first, second, *rest = [
        case
        for case in PLANTED_CONTRACT_FIELDS
        if case[0].split("/", 1)[0] in RECORD_FAMILIES
    ]
    assert _holes(root, (first, second, *rest)) == ([], [], [])
    assert _holes(root, (second, second, *rest)) == ([first[0]], [], [second[0]])
    (root / first[0]).unlink()
    assert _holes(root, (first, second, *rest)) == ([], [first[0]], [])


def test_no_contract_escapes_by_its_name_or_its_depth(tmp_path: Path) -> None:
    """A plain .json file, a deeper folder and a new family are all seen."""
    root = _copy_contracts(tmp_path)
    assert _families(root) == {*RECORD_FAMILIES, "mobility.v1", "release.v1"}
    for relative in ("wages.v1/pay_slip.json", "wages.v1/more/pay_slip.schema.json"):
        path = root / relative
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(root / "wages.v1/salary_file.schema.json", path)
        assert _holes(root, PLANTED_CONTRACT_FIELDS) == ([relative], [], [])
        path.unlink()
    path = root / "pensions.v1/more/pension.json"
    path.parent.mkdir(parents=True)
    shutil.copyfile(root / "wages.v1/salary_file.schema.json", path)
    assert _families(root) - _families(REPO / "contracts") == {"pensions.v1"}


@pytest.mark.parametrize(
    ("relative", "field", "category"),
    PLANTED_CONTRACT_FIELDS,
    ids=[case[0] for case in PLANTED_CONTRACT_FIELDS],
)
def test_a_personal_field_in_a_json_contract_fails(
    tmp_path: Path, relative: str, field: str, category: str
) -> None:
    """A planted personal field in a copied JSON contract fails."""
    root = _copy_contracts(tmp_path)
    assert not scan_tree((root,), repository=tmp_path).violations
    path = root / relative
    _plant_property(path, field)
    scan = scan_tree((root,), repository=tmp_path)
    assert any(
        item.path == str(path) and item.field == field and item.category == category
        for item in scan.violations
    )


def test_a_nested_json_field_fails(tmp_path: Path) -> None:
    """A personal field two objects deep in a JSON document fails."""
    path = tmp_path / "worker_nested.json"
    path.write_text(
        json.dumps(
            {
                "outer": {
                    "inner": {"properties": {"gender": {"type": "string"}}},
                }
            }
        ),
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [(item.path, item.field, item.category) for item in scan.violations] == [
        (str(path), "gender", "sex")
    ]


def test_a_pay_record_is_judged(tmp_path: Path) -> None:
    """A salary Python record is judged, so a gender field fails."""
    path = tmp_path / "salary_row.py"
    path.write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class SalaryRow:\n"
        "    record_key: str\n"
        "    gender: str\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [
        (item.path, item.schema, item.field, item.category) for item in scan.violations
    ] == [(str(path), "SalaryRow", "gender", "sex")]


def test_an_unnamed_contract_refuses(tmp_path: Path) -> None:
    """A JSON file under contracts whose folder is not in the table refuses."""
    root = _copy_contracts(tmp_path)
    folder = root / "unnamed.v1"
    folder.mkdir()
    planted = folder / "row.schema.json"
    planted.write_text(
        '{"properties": {"record_key": {"type": "string"}}}', encoding="utf-8"
    )
    with pytest.raises(ValueError) as caught:
        scan_tree((root,))
    assert str(planted) in str(caught.value)


@pytest.mark.parametrize(
    "payload",
    ["{not json", "[1, 2]"],
    ids=["invalid", "not-object"],
)
def test_a_broken_json_contract_refuses(tmp_path: Path, payload: str) -> None:
    """Invalid JSON, or a top that is not an object, refuses and names the path."""
    root = tmp_path / "contracts"
    folder = root / "wages.v1"
    folder.mkdir(parents=True)
    path = folder / "broken.schema.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        scan_tree((root,))
    assert str(path) in str(caught.value)


@pytest.mark.parametrize(
    "field",
    [
        "sexes",
        "genders",
        "nationalities",
        "age_bands",
        "ages",
        "ethnicities",
        "religions",
        "languages",
        "dates_of_birth",
    ],
)
def test_a_plural_name_fails(tmp_path: Path, field: str) -> None:
    """A plural form of a forbidden personal field on a worker record fails."""
    path = tmp_path / "worker_records.py"
    path.write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class WorkerRecord:\n"
        "    record_key: str\n"
        f"    {field}: str\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [(item.schema, item.field) for item in scan.violations] == [
        ("WorkerRecord", field)
    ]


@pytest.mark.parametrize(
    "field",
    ["worker_gender", "head_nationality", "person_age_band", "workers_genders"],
)
def test_a_compound_name_fails(tmp_path: Path, field: str) -> None:
    """A compound name that holds a forbidden personal field fails."""
    path = tmp_path / "worker_records.py"
    path.write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class WorkerRecord:\n"
        "    record_key: str\n"
        f"    {field}: str\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [(item.schema, item.field) for item in scan.violations] == [
        ("WorkerRecord", field)
    ]


@pytest.mark.parametrize("field", ["sex_date_of_birth", "date_of_birth_sex"])
def test_the_longest_denied_run_names_the_group(field: str) -> None:
    """The longest run of denied words decides, wherever it stands in the name."""
    assert _denied_category(field) == "age"


@pytest.mark.parametrize(
    "field",
    [
        "stage",
        "wages",
        "average",
        "usage",
        "message",
        "passage_code",
        "sector",
        "address_status",
        "business_class",
    ],
)
def test_an_ordinary_word_passes(tmp_path: Path, field: str) -> None:
    """An ordinary word that only resembles a forbidden name still passes."""
    path = tmp_path / "worker_records.py"
    path.write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class WorkerRecord:\n"
        "    record_key: str\n"
        f"    {field}: str\n",
        encoding="utf-8",
    )
    scan = scan_tree((tmp_path,))
    assert [schema.name for schema in scan.schemas] == ["WorkerRecord"]
    assert scan.violations == ()


SPELL = PYTHON_RECORDS[0]


@pytest.mark.parametrize(
    "field",
    ["nationality_groups", "worker_nationality_group", "nationality_group_ar"],
)
def test_an_admitted_name_admits_no_other_form(tmp_path: Path, field: str) -> None:
    """The nationality_group permission admits that exact name only."""
    file, name = SPELL
    right = _text_of(name, ["spell_key", "nationality_group"])
    assert _scan_text(tmp_path / "right", file, right) == []
    other = _text_of(name, ["spell_key", field])
    assert _scan_text(tmp_path / "other", file, other) == [f"{name}:{field}"]


def test_the_arabic_twin_of_a_denied_name_fails(tmp_path: Path) -> None:
    """A closing _ar hides no name."""
    denied = tmp_path / "denied"
    denied.mkdir()
    (denied / "worker_records.py").write_text(
        "from dataclasses import dataclass\n\n\n"
        "@dataclass(frozen=True)\n"
        "class WorkerRecord:\n"
        "    record_key: str\n"
        "    gender_ar: str\n",
        encoding="utf-8",
    )
    assert [
        (item.schema, item.field, item.category)
        for item in scan_tree((denied,)).violations
    ] == [("WorkerRecord", "gender_ar", "sex")]
