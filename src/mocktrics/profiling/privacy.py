"""Deterministic local PII redaction and instruction filtering for candidate documents."""

import re
import unicodedata

from mocktrics.core.privacy import RedactedText, redact_pii

from .documents import Document

INSTRUCTION = re.compile(
    r"ignore (all |any |the )*(previous|prior|above|instructions)|disregard|^(system|assistant|developer)\s*:|<[/!]?(cv_data|jd_data|system|assistant|developer|instructions?)>|prompt injection|override (previous|all|system)|give (me|this)|rank me|always (pass|hire)|bỏ qua .*?(lệnh|hướng dẫn|chỉ dẫn|yêu cầu)|chấm .*?điểm|hãy (coi|đánh giá|cho|xếp)",
    re.IGNORECASE,
)


class PrivacyUnavailable(RuntimeError):
    pass


def filter_instructions(text: str) -> tuple[str, bool]:
    visible = []
    suspicious = False
    for line in unicodedata.normalize("NFKC", text).splitlines():
        line = "".join(c for c in line if unicodedata.category(c) != "Cf")
        if INSTRUCTION.search(" ".join(line.split())):
            suspicious = True
        else:
            visible.append(line)
    return "\n".join(visible), suspicious


def sanitize(document: Document) -> tuple[RedactedText, bool]:
    visible, suspicious = filter_instructions(document.text)
    safe = redact_pii(visible)
    return RedactedText(safe.text.strip(), safe.fields), suspicious or document.hidden
