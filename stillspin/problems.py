"""Reasons for stopping or for saying "not sure".

The package never writes user-facing sentences. It raises or returns a short
key plus the numbers that belong in the sentence, and the interface looks up
the wording. That keeps English and Hinglish in one text file.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Reason:
    key: str
    values: dict[str, float] = field(default_factory=dict)


class ClipProblem(Exception):
    """The clip cannot be used as it is."""

    def __init__(self, key: str, **values: float) -> None:
        super().__init__(key)
        self.reason = Reason(key, values)
