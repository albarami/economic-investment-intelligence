"""The assembly refusal class, apart so fetch-loop modules need not load assembly.

It imports nothing of the package: ``release_profile`` raises it from inside the
fetch machinery closure, and ``assembly`` re-exports this same class.
"""


class AssemblyError(ValueError):
    """A fixed assembly refusal, without a path, value or upstream diagnostic."""
