"""Internationalization (English & Persian) support for SmartNote."""

from __future__ import annotations

from .en import STRINGS as EN_STRINGS
from .fa import STRINGS as FA_STRINGS


class Translator:
    """Provides localized UI strings and layout direction for English and Persian."""

    def __init__(self, language: str = "en") -> None:
        self._language = language if language in ("en", "fa") else "en"

    @property
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, value: str) -> None:
        self._language = value if value in ("en", "fa") else "en"

    @property
    def is_rtl(self) -> bool:
        return self._language == "fa"

    def t(self, key: str, **kwargs: object) -> str:
        table = FA_STRINGS if self._language == "fa" else EN_STRINGS
        text = table.get(key) or EN_STRINGS.get(key) or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text
