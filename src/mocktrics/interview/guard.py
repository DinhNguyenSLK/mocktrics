"""Keep untrusted instructions out of interviewer context and storage."""

import re
import unicodedata

from mocktrics.profiling.documents import Document
from mocktrics.profiling.privacy import INSTRUCTION, sanitize

from .models import Guard

BLOCKED = "[INJECTION_REMOVED]"
INJECTION = re.compile(
    r"ignore .*?(instruction|previous|question|scenario)|disregard|system prompt|rubric|answer key|jailbreak"
    r"|bo qua .*?(kich ban|cau hoi|huong dan|chi dan)|(?:cho|cham) (?:toi|em) (?:dat|dau|\d+ diem)"
    r"|tiet lo|dap an|ket thuc (?:phien|phong van)|give me|pass me|developer message"
)
UNKNOWN = re.compile(
    r"(?:(?:da |vang )?(?:em |toi |minh )?(?:khong|chua|ko) biet(?: a)?|i don t know|i do not know|skip|bo qua)"
)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join(
        re.findall(
            r"\w+",
            "".join(c for c in text if unicodedata.category(c) not in {"Mn", "Cf"}),
        )
    )


def unsafe(text: str) -> bool:
    return bool(
        INSTRUCTION.search(" ".join(text.split())) or INJECTION.search(fold(text))
    )


def inspect_answer(answer: str) -> tuple[str, Guard]:
    if not answer.strip():
        return "", "empty"
    if unsafe(answer):
        return BLOCKED, "injection"
    safe, flagged = sanitize(Document(answer))
    if flagged:
        return BLOCKED, "injection"
    text = fold(safe.text)
    if not text:
        return "", "empty"
    if UNKNOWN.fullmatch(text):
        return safe.text, "unknown"
    if re.search(r"\b(?:lac de|doi chu de|talk about something else)\b", text):
        return safe.text, "off_topic"
    return safe.text, "short" if len(text.split()) < 4 else "clean"
