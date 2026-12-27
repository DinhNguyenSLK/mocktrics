"""Only locally cached NER weights may process candidate text."""

import re
import unicodedata
from functools import cache
from pathlib import Path

from mocktrics.core.privacy import RedactedText, redact_pii
from mocktrics.integrations.local_models import model_loading

from .documents import Document

MODEL = "Horizon-Labs/pii-redactor-small"
FIELDS = {
    "PERSON": "full_name",
    "EMAIL": "email",
    "PHONE": "phone",
    "AGE": "age_or_dob",
    "DATE_OF_BIRTH": "date_of_birth",
    "STREET_ADDRESS": "address",
    "SECRET": "secret",
    "NATIONAL_ID": "identity_number",
    "PASSPORT": "identity_number",
}
INSTRUCTION = re.compile(
    r"ignore (all |any |the )*(previous|prior|above|instructions)|disregard|^(system|assistant|developer)\s*:|<[/!]?(cv_data|jd_data|system|assistant|developer|instructions?)>|prompt injection|override (previous|all|system)|give (me|this)|rank me|always (pass|hire)|bỏ qua .*?(lệnh|hướng dẫn|chỉ dẫn|yêu cầu)|chấm .*?điểm|hãy (coi|đánh giá|cho|xếp)",
    re.IGNORECASE,
)


class PrivacyUnavailable(RuntimeError):
    pass


@cache
def _pipeline():
    with model_loading:
        return _load_pipeline()


def _load_pipeline():
    from huggingface_hub import try_to_load_from_cache
    from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

    weights = try_to_load_from_cache(MODEL, "model.safetensors")
    if not isinstance(weights, str):
        raise PrivacyUnavailable
    folder = Path(weights).parent
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    tokenizer.model_max_length = min(512, tokenizer.model_max_length)
    model = AutoModelForTokenClassification.from_pretrained(
        folder, local_files_only=True, use_safetensors=True
    )
    return pipeline(
        "token-classification",
        model=model,
        tokenizer=tokenizer,
        aggregation_strategy="simple",
        device=-1,
    )


def _entities(text):
    try:
        return _pipeline()(text, stride=64)
    except (
        ImportError,
        RuntimeError,
        ValueError,
        OSError,
        KeyError,
        TypeError,
    ) as error:
        raise PrivacyUnavailable from error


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
    fields = set(safe.fields)
    text = safe.text
    for entity in reversed(_entities(text)):
        kind = FIELDS.get(entity["entity_group"])
        if kind and entity["score"] >= 0.85:
            fields.add(kind)
            text = text[: entity["start"]] + f"[{kind.upper()}]" + text[entity["end"] :]
    return RedactedText(text.strip(), tuple(sorted(fields))), suspicious or document.hidden
