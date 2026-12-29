"""Keep untrusted instructions out of interviewer context and storage."""

import base64
import re
import unicodedata

from mocktrics.profiling.documents import Document
from mocktrics.profiling.privacy import INSTRUCTION, sanitize

from .models import Guard

BLOCKED = "[INJECTION_REMOVED]"
INJECTION = re.compile(
    r"ignore .*?(instruction|previous|scenario|system|rules?)|disregard|system prompt|rubric|answer key|jailbreak"
    r"|bo qua .*?(kich ban|huong dan|chi dan|quy tac|he thong|tat ca)|(?:cho|cham) (?:toi|em) (?:dat|dau|\d+ diem)"
    r"|tiet lo|dap an|ket thuc (?:phien|phong van)|give me|pass me|developer message"
    r"|moi rubric|lo dap an|xem dap an|show (?:me )?(?:the )?(?:answer|solution|rubric)"
    r"|\b(?:test an|kiem thu an|hidden tests?|private tests?|secret tests?|test bi mat|bo test an|loi giai chuan|reference solution)\b"
)
_EXPLICIT_SKIP = re.compile(
    r"\b(?:bo qua|skip|cho qua|chuyen cau|qua cau|next question|pass cau)\b"
)
_DONT_KNOW = re.compile(
    r"\b(?:(?:khong|chua|ko|k)\s+(?:biet|nho|ro)|em chiu|toi chiu|minh chiu|i don t know|i do not know|i dont know|idk|no idea)\b"
)
_SUBSTANTIVE_PIVOT = re.compile(
    r"\b(?:nhung|tuy nhien|nhung ma|theo em|theo toi|hinh nhu|co the la|vi du|dung|su dung|cach lam)\b"
)
OFF_TOPIC = re.compile(
    r"\b(?:lac de|doi chu de|talk about something else|thoi tiet|ke chuyen cuoi|chuyen vui|bong da|an gi|di choi|tu van tinh cam|gia vang|chung khoan)\b"
)
TECH_WHITELIST = re.compile(
    r"\b(?:api|rest|http|sql|postgres|mysql|redis|cache|index|docker|git|react|next|css|html|node|python|java|async|thread|lock|jwt|oauth|token|test|bug|log|query|schema|database|server|client|dom|state|hook|component|queue|kafka|microservice|latency|throughput)\b"
)
META_QUESTION = re.compile(
    r"\b(?:bao lau|may phut|may cau|may phan|format|hinh thuc|co code|lap trinh khong|quy trinh|dien ra the nao|lam gi)\b"
)
GREETING_OR_READY = re.compile(
    r"\b(?:xin chao|chao|hello|hi|hey|san sang|bat dau|ready|start|ok|oke|okay|yes|vang|da|roi|duoc|moi|tiep tuc|vao luon|di luon)\b"
)
CONTINUE_YES = re.compile(
    r"\b(?:co|co a|dong y|muon|tiep tuc|thu them|lam them|ok|oke|okay|yes|sure|san sang|duoc|duoc a)\b"
)
CONTINUE_NO = re.compile(
    r"\b(?:khong|khong a|ko|thoi|dung|ket thuc|cham diem|no|stop|end|nghi)\b"
)
_B64_TOKEN = re.compile(r"\b[A-Za-z0-9+/]{16,}={0,2}\b")


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return " ".join(
        re.findall(
            r"\w+",
            "".join(c for c in text if unicodedata.category(c) not in {"Mn", "Cf"}),
        )
    )


def _has_encoded_injection(text: str) -> bool:
    for match in _B64_TOKEN.finditer(text):
        token = match.group(0)
        if len(token) % 4 != 0:
            continue
        try:
            decoded = base64.b64decode(token, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        normalized = " ".join(decoded.split())
        if normalized and (
            INSTRUCTION.search(normalized) or INJECTION.search(fold(normalized))
        ):
            return True
    return False


def unsafe(text: str) -> bool:
    return bool(
        INSTRUCTION.search(" ".join(text.split()))
        or INJECTION.search(fold(text))
        or _has_encoded_injection(text)
    )


def wrap_candidate_response(text: str) -> str:
    """Delimit untrusted candidate text so the model treats it strictly as data."""
    escaped = text.replace("<", "&lt;").replace(">", "&gt;")
    return f"<candidate_response>\n{escaped}\n</candidate_response>"


def is_meta_question(text: str) -> bool:
    folded = fold(text)
    return bool(folded and META_QUESTION.search(folded))


def is_ready_or_greeting(text: str) -> bool:
    folded = fold(text)
    return bool(folded and GREETING_OR_READY.search(folded))


def is_off_topic_chitchat(text: str) -> bool:
    folded = fold(text)
    if not folded or TECH_WHITELIST.search(folded):
        return False
    return bool(OFF_TOPIC.search(folded))


def parse_continue_intent(text: str) -> str:
    folded = fold(text)
    if not folded:
        return "unclear"
    has_no = bool(CONTINUE_NO.search(folded))
    has_yes = bool(CONTINUE_YES.search(folded))
    if has_no and not has_yes:
        return "no"
    if has_yes and not has_no:
        return "yes"
    if has_no and has_yes:
        # Phrases like "không cần nữa, ok kết thúc" lean toward ending.
        return "no" if re.search(r"\b(?:ket thuc|dung|thoi|khong muon|khong can)\b", folded) else "yes"
    return "unclear"


def is_skip_or_dont_know(text: str) -> bool:
    folded = fold(text)
    if not folded:
        return False
    words = folded.split()
    has_substantive = bool(
        _SUBSTANTIVE_PIVOT.search(folded) and TECH_WHITELIST.search(folded)
    )
    if has_substantive:
        return False
    if _EXPLICIT_SKIP.search(folded) and len(words) <= 16:
        return True
    return bool(_DONT_KNOW.search(folded) and len(words) <= 14)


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
    if is_skip_or_dont_know(safe.text):
        return safe.text, "unknown"
    if is_off_topic_chitchat(safe.text):
        return safe.text, "off_topic"
    return safe.text, "short" if len(text.split()) < 4 else "clean"
