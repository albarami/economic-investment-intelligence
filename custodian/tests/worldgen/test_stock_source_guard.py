"""Worldgen modules and the parameter file open no private setting."""

from pathlib import Path

from custodian.tests.repository_root import repository_root

ROOT = repository_root(Path(__file__))
WORLDGEN = ROOT / "custodian/src/eii_custodian/worldgen"
PARAMETER_FILE = ROOT / "custodian/worldgen/calibration_manifest.yaml"
FORBIDDEN = (
    "EII_CALIBRATION_TABLE",
    "EII_CALIBRATION_FORMAT",
    "EII_NATIONALITY_GROUPS_FILE",
    "EII_ACTIVITY_CLASSIFICATION",
)
ENV_USES = ("os.environ", "os.getenv")


def test_worldgen_and_parameters_have_no_private_door() -> None:
    paths = [
        *sorted(path for path in WORLDGEN.rglob("*.py") if path.is_file()),
        PARAMETER_FILE,
    ]
    assert PARAMETER_FILE.is_file()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN:
            assert name not in text, path
        if path.suffix == ".py":
            for use in ENV_USES:
                assert use not in text, path
