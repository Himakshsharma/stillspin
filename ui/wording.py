"""Look up sentences in wording.toml."""

import tomllib
from functools import cache
from pathlib import Path
from typing import Any

from stillspin.problems import Reason

LANGUAGES = {"en": "English", "hi": "Hinglish"}


@cache
def load() -> dict[str, dict[str, Any]]:
    with (Path(__file__).parent / "wording.toml").open("rb") as file:
        return tomllib.load(file)


class Wording:
    def __init__(self, language: str) -> None:
        self.language = language
        self._sentences = load()[language]

    def __call__(self, key: str, **values: object) -> str:
        sentence: str = self._sentences[key]
        return sentence.format(**values) if values else sentence

    def reason(self, reason: Reason) -> str:
        sentence: str = self._sentences["reasons"][reason.key]
        return sentence.format(**reason.values)
