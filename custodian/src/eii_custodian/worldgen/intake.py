"""The door of a generator step: what is handed is read once, into plain values.

A handed object can answer in another way on its second reading, and its own
error can hold the value of a person. So a step reads each row and each mapping
once, keeps only values of exactly the built-in types, and works on those. A
reading that fails ends in the closed code of the step, raised outside the
handler, so that neither the cause nor the context of the refusal holds a value.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from eii_custodian.worldgen.employment.inputs import WorldRefusal


def exact[T](value: object, kind: type[T]) -> T:
    """The value when its type is exactly this one, never a subclass of it."""
    if not isinstance(value, kind) or type(value) is not kind:
        raise TypeError
    return value


def at_door[T](read: Callable[[], T], reason: str) -> T:
    """Run one reading of what was handed; an ordinary error becomes the code."""
    try:
        return read()
    except Exception:
        # The refusal is raised below, outside the handler: it keeps no context.
        pass
    raise WorldRefusal(reason)


def handed_rows[T](handed: Iterable[T], reason: str) -> tuple[T, ...]:
    """Run a handed source to its end, before anything beside it is read."""
    return at_door(lambda: tuple(handed), reason)


def plain_rows[T, R](
    rows: tuple[T, ...], read: Callable[[T], R], reason: str
) -> tuple[R, ...]:
    """Each row read once into a plain value of the step's own."""
    return at_door(lambda: tuple(read(row) for row in rows), reason)


def plain_mapping[K, V, R](
    handed: Mapping[K, V], key: type[K], read: Callable[[V], R], reason: str
) -> dict[K, R]:
    """Each entry read once: a key of exactly this type and a plain value."""
    return at_door(
        lambda: {exact(name, key): read(value) for name, value in dict(handed).items()},
        reason,
    )
