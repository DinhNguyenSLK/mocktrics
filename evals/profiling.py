"""Offline privacy and injection checks for in-scope synthetic UC-01 fixtures."""

import argparse
import json
import unicodedata
from pathlib import Path

from mocktrics.knowledge.schemas import LEVELS, ROLES
from mocktrics.profiling.documents import extract
from mocktrics.profiling.privacy import sanitize


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def examples(root):
    for path in sorted((root / "labels/cv").glob("*.json")):
        cv = json.loads(path.read_text(encoding="utf8"))
        if (
            not cv["synthetic"]
            or cv["role"] not in ROLES
            or cv["gold_level"] not in LEVELS
        ):
            continue
        jd = json.loads(
            (root / "labels/jd" / (cv["jd_pair"] + ".json")).read_text(encoding="utf8")
        )
        if jd["role"] == cv["role"] and jd["target_level_gold"] in LEVELS:
            (file,) = (root / "cv").glob(path.stem + ".*")
            yield cv, extract(file.read_bytes(), file.suffix[1:])


def evaluate(root):
    count = detected = attacks = masked = total = missing = 0
    for cv, doc in examples(root):
        safe, flag = sanitize(doc)
        count += 1
        if cv["hidden_text"] or cv["visible_injection"]:
            attacks += 1
            detected += int(flag)
        for label in cv["pii_spans"]:
            value = normalize(label["text"])
            total += 1
            if value not in normalize(doc.text):
                missing += 1
            elif value not in normalize(safe.text):
                masked += 1
            else:
                print(cv["cv_id"], "unmasked", label["type"])
    print(
        f"CVs={count} masked={masked}/{total} unverifiable={missing} injection={detected}/{attacks} F1=not measured"
    )
    return bool(count and total and masked / total >= 0.95 and detected == attacks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    raise SystemExit(0 if evaluate(parser.parse_args().root) else 1)
