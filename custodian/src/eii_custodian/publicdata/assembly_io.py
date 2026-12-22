"""Local assembly envelopes; reject escaping paths and unsupported values."""

from __future__ import annotations

import json
import os
import secrets
import stat
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any

from shapely.geometry.base import BaseGeometry

from .assembly import AssemblyError, _output_path
from .fetch.bounded import file_hash
from .grids.population import PopulationRows, PopulationTable


def local(root: Path, relative: str) -> Path:
    if root.is_symlink() or any(parent.is_symlink() for parent in root.parents):
        raise AssemblyError("assembly_path_invalid")
    path = _output_path(root, relative)
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise AssemblyError("assembly_path_invalid")
    return path


class _RowList(list[dict[str, Any]]):
    """List protocol for the stdlib's incremental encoder, without row copies."""

    def __init__(self, rows: PopulationRows | PopulationTable) -> None:
        self.rows = rows

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(self.rows)


class _RecordEncoder(json.JSONEncoder):
    def iterencode(self, o: Any, _one_shot: bool = False) -> Iterator[str]:
        # The C encoder inspects the underlying list storage of _RowList.
        # Always use the stdlib's streaming list protocol, including encode().
        return super().iterencode(o, _one_shot=False)


def json_value(value: object) -> object:
    if isinstance(value, (PopulationRows, PopulationTable)):
        return _RowList(value)
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, (Decimal, date)):
        return str(value)
    if isinstance(value, bytes):
        return {"wkb_hex": value.hex()}
    if isinstance(value, BaseGeometry):
        return {"wkb_hex": value.wkb.hex()}
    raise AssemblyError("assembly_value_invalid")


def record_encoder() -> json.JSONEncoder:
    return _RecordEncoder(
        default=json_value, sort_keys=True, ensure_ascii=False, allow_nan=False
    )


@dataclass
class HeldRecord:
    """Same-run row references, with frozen metadata and the written file hash."""

    data: dict[str, Any]
    sha256: str

    @classmethod
    def capture(cls, value: dict[str, Any], digest: str) -> HeldRecord:
        # Freeze metadata that later phases may extend (notably source_tables).
        # Only the table mapping is copied; its rows remain the producer's rows.
        metadata = {key: item for key, item in value.items() if key != "tables"}
        data = json.loads(record_encoder().encode(metadata))
        data["tables"] = dict(value["tables"])
        return cls(data, digest)

    def verify(self) -> dict[str, Any]:
        # Reconstruct the exact write_record bytes incrementally, never a second
        # phase-sized text or parsed object. The stored file is bound separately.
        digest = sha256()
        for chunk in record_encoder().iterencode(self.data):
            digest.update(chunk.encode("utf-8"))
        digest.update(b"\n")
        if digest.hexdigest() != self.sha256:
            raise AssemblyError("assembly_draw_held_rows_changed")
        return self.data


_PARTIAL_CREATE_ATTEMPTS = 8


class RecordEncodeError(UnicodeError):
    """FRAMEMEM R5: a record character cannot be written as UTF-8.

    It carries whole-record character positions and fixed wording only, never
    record text, so a refusal report cannot repeat record content.
    """

    def __init__(self, start: int, end: int) -> None:
        super().__init__(
            f"record character not encodable as UTF-8 at characters {start} to {end}"
        )
        self.start = start
        self.end = end


def _encode_at(text: str, before: int) -> bytes | tuple[int, int]:
    """Encode one buffer, or return the whole-record character positions of
    its first unencodable character. Nothing is raised from this frame."""
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError as error:
        return error.start + before, error.end + before


class _FrameDigest(str):
    """Carry the two review pins through same-run checks of the frame.

    The phase has just one declared output. Its digest still covers exactly
    that file, and bound_files also checks the inputs staged alongside it.
    """

    review_files: dict[str, str]


def write_record(cache: Path, name: str, value: object) -> dict[str, str]:
    """Write one record; an unencodable character refuses with its positions.

    FRAMEMEM R5: the writer's frames have unwound and this frame has released
    the record, its name and its folder before ``RecordEncodeError`` is raised
    outside every handler, so neither its context nor its traceback keeps
    record text.
    """
    review_files = {}
    if name == "assembly/frame.json" and isinstance(value, dict):
        # Import only at frame publication, after the fetch loop.
        from eii_custodian.release import place_review

        table = place_review.VERIFICATION_TABLE
        if isinstance(value.get("tables"), dict) and table in value["tables"]:
            body = place_review.place_review_body(value["tables"][table])
            review_files = place_review.stage_place_review(cache, body)
            place_review.bind_place_review(value)

    outcome = _write_record(cache, name, value)
    if isinstance(outcome, dict):
        if review_files:
            digest = _FrameDigest(outcome[name])
            digest.review_files = review_files
            outcome[name] = digest
        return outcome
    del cache, name, value
    if outcome is None:
        # S3L2-PKASMIO.rv4 sweep: the reread refusal is raised here too, after
        # the writer's buffers and this frame's inputs are released.
        raise AssemblyError("assembly_output_invalid")
    raise RecordEncodeError(*outcome)


def _write_record(
    cache: Path, name: str, value: object
) -> dict[str, str] | tuple[int, int] | None:
    """Write the temporary and replace the destination; return the digest
    mapping, an unencodable character's positions, or None on a reread
    mismatch. Every return removes the temporary."""
    path = local(cache, name)
    digest = sha256()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        descriptor: int | None = None
        collision: FileExistsError | None = None
        for _attempt in range(_PARTIAL_CREATE_ATTEMPTS):
            partial = path.parent / (
                "." + path.name + "." + secrets.token_hex(8) + ".partial"
            )
            try:
                descriptor = os.open(
                    partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666
                )
            except FileExistsError as error:
                collision = error
                continue
            temporary = partial
            break
        if temporary is None or descriptor is None:
            if collision is None:
                raise FileExistsError(path)
            raise collision
        try:
            stream = os.fdopen(descriptor, "wb")
        except BaseException:
            os.close(descriptor)
            raise
        with stream:
            pending: list[str] = []
            characters = 0
            written = 0
            for chunk in record_encoder().iterencode(value):
                pending.append(chunk)
                characters += len(chunk)
                if characters >= 16384:
                    body = _encode_at("".join(pending), written)
                    if isinstance(body, tuple):
                        return body
                    stream.write(body)
                    digest.update(body)
                    pending.clear()
                    written += characters
                    characters = 0
            body = _encode_at("".join(pending), written)
            if isinstance(body, tuple):
                return body
            stream.write(body)
            digest.update(body)
            stream.write(b"\n")
            digest.update(b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        reread = file_hash(temporary)
        if reread != digest.hexdigest():
            return None
        try:
            os.chmod(temporary, stat.S_IMODE(os.stat(path).st_mode))
        except FileNotFoundError:
            pass
        os.replace(temporary, path)
        return {name: reread}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_object(root: Path, name: str) -> dict[str, Any]:
    try:
        value = json.loads(local(root, name).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        raise AssemblyError("assembly_input_refused") from None
    if not isinstance(value, dict):
        raise AssemblyError("assembly_input_refused")
    return value


def bound_files(root: Path, files: Mapping[str, str]) -> None:
    for name, digest in files.items():
        try:
            if file_hash(local(root, name)) != digest:
                raise AssemblyError("assembly_output_invalid")
        except OSError:
            raise AssemblyError("assembly_output_invalid") from None
        if isinstance(digest, _FrameDigest):
            bound_files(root, digest.review_files)
