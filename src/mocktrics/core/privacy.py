"""Redact structured fields and common CV text before model calls."""

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field

from pydantic import JsonValue

from . import pii_patterns as patterns


@dataclass(frozen=True)
class RedactedText:
    text: str = field(repr=False)
    fields: tuple[str, ...]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[^\S\n]+", " ", text)


def _fold(text: str) -> str:
    # One folded character per input character keeps the original offsets.
    return "".join(
        unicodedata.normalize("NFD", c)[0]
        for c in text.translate(patterns.VIETNAMESE_D)
    )


def _spans(text: str) -> Iterator[tuple[int, int, str]]:
    folded = _fold(text)
    for match in patterns.LABELED_FIELD.finditer(folded):
        kind = next(key for key in patterns.LABELS if match[key])
        yield *match.span("field"), kind
    for value, rules in ((text, patterns.TEXT_RULES), (folded, patterns.CONTEXT_RULES)):
        for kind, rule in rules:
            for match in rule.finditer(value):
                yield *match.span(), kind
    for match in patterns.VIETNAMESE_NAME.finditer(text):
        yield *match.span(), "full_name"


def redact_pii(text: str) -> RedactedText:
    text = _normalize(text)
    chunks = []
    fields = set()
    cursor = 0
    for start, end, kind in sorted(_spans(text)):
        fields.add(kind)
        if start >= cursor:
            chunks.extend((text[cursor:start], f"[{kind.upper()}]"))
        cursor = max(cursor, end)
    chunks.append(text[cursor:])
    return RedactedText("".join(chunks), tuple(sorted(fields)))


def _protected(key: str) -> bool:
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key)
    label = (
        _fold(_normalize(label)).replace("_", " ").replace("-", " ").strip().casefold()
    )
    return label.replace(" ", "_") in patterns.PROTECTED_FIELDS or bool(
        patterns.FIELD_NAME.fullmatch(label)
    )


def redact_fields(value: JsonValue) -> JsonValue:
    """Drop protected keys in JSON objects and mask their remaining text values."""
    if isinstance(value, dict):
        return {
            key: redact_fields(item)
            for key, item in value.items()
            if not _protected(key)
        }
    if isinstance(value, list):
        return [redact_fields(item) for item in value]
    if isinstance(value, str):
        return redact_pii(value).text
    return value
