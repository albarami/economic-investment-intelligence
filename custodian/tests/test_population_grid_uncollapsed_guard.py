"""Keep imports of the uncollapsed population grid out of the weight reader."""

import ast


def scan_source(source: str) -> list[int]:
    """Report native grid imports, including relative and aliased from-imports."""
    hits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            targets = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom):
            targets = [f"{node.module}.{name.name}" for name in node.names]
        else:
            continue
        if any(".publicdata.grids." in f".{target}." for target in targets):
            hits.append(node.lineno)
    return hits


def test_direct_and_from_imports_of_the_native_grid():
    assert scan_source("import eii_custodian.publicdata.grids.population as p") == [1]
    assert scan_source("from eii_custodian.publicdata.grids import population") == [1]
    relative = "from ..publicdata.grids.population import read_population"
    assert scan_source(relative) == [1]
    allowed = "from eii_custodian.publicdata.frame.grid import point_cell"
    assert scan_source(allowed) == []
