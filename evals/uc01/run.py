"""UC-01 CV & JD profiling evaluation runner with Markdown + JSON reporting.

Usage:
    uv run python -m evals.uc01.run --mode offline
    uv run python -m evals.uc01.run --mode live --max-requests 60
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
from typing import Any, Literal

import httpx
import pymupdf as pdf
from pydantic import BaseModel

from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.integrations.router import InvalidOutput, ModelError, Router
from mocktrics.knowledge.schemas import LEVELS, Level, Role
from mocktrics.profiling.analysis import analyze
from mocktrics.profiling.documents import Document, extract
from mocktrics.profiling.inference import LLMTargetInference, infer_target
from mocktrics.profiling.models import (
    CompetencyProfile,
    Evidence,
    ExtractedRequirement,
    ExtractedRequirements,
    Findings,
)
from mocktrics.profiling.privacy import sanitize
from mocktrics.profiling.roles import RolePolicy
from mocktrics.profiling.target import Target
from mocktrics.profiling.timeline import timeline

Mode = Literal["offline", "live"]
Status = Literal["PASS", "FAIL", "SKIP"]

DEFAULT_DATA_DIR = Path("evals/data")
DEFAULT_REPORT_PATH = Path("evals/uc01/report.md")
DEFAULT_JSON_REPORT_PATH = Path("evals/uc01/results.json")
DEFAULT_OUTPUTS_DIR = Path("evals/uc01/outputs")
FALLBACK_JD_BY_ROLE: dict[Role, tuple[str, Level]] = {
    "backend": ("JD-01", "junior"),
    "frontend": ("JD-08", "junior"),
}
PII_PASS_THRESHOLD = 0.95
EVIDENCE_F1_THRESHOLD = 0.75


def normalize_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


@dataclass(frozen=True)
class CvCase:
    cv_id: str
    cv_path: Path
    jd_id: str
    jd_text: str
    role: Role
    target_level: Level
    cv_label: dict[str, Any]
    jd_label: dict[str, Any]
    remapped: bool


@dataclass
class CvResult:
    cv_id: str
    jd_id: str
    role: Role
    target_level: Level
    remapped: bool
    pii_masked: int = 0
    pii_total: int = 0
    pii_unverifiable: int = 0
    unmasked_types: list[str] = field(default_factory=list)
    trace_clean: bool = True
    payload_clean: bool = True
    schema_valid: bool | None = None
    quotes_grounded: bool | None = None
    tp: int = 0
    fp: int = 0
    fn: int = 0
    gaps_count: int = 0
    red_flags: list[str] = field(default_factory=list)
    output_json: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class CheckOutcome:
    name: str
    target: str
    measured: str
    status: Status
    detail: str = ""


class RequestBudget:
    """Thread-safe cap on billable LLM requests in live mode."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self._lock = Lock()

    def reserve(self, _request: httpx.Request | None = None) -> None:
        with self._lock:
            if self.used >= self.limit:
                raise RuntimeError(
                    f"Live evaluation request budget exhausted ({self.limit})"
                )
            self.used += 1


class CapturingRouter:
    """Wrap a real or stubbed Router to inspect prompts/payloads crossing the LLM boundary."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls: list[dict[str, str]] = []

    def generate(self, run: Run, text: str, schema: type[BaseModel], *, task: str = ""):
        self.calls.append(
            {"kind": "cv", "text": text, "task": task, "schema": schema.__name__}
        )
        return self.inner.generate(run, text, schema, task=task)

    def generate_jd(self, run: Run, text: str, schema: type[BaseModel], *, task: str):
        self.calls.append(
            {"kind": "jd", "text": text, "task": task, "schema": schema.__name__}
        )
        return self.inner.generate_jd(run, text, schema, task=task)


class ScriptedRouter:
    """Deterministic Router double for schema-repair, validator, and prompt-contract checks."""

    def __init__(
        self,
        *,
        jd_failures: int = 0,
        cv_failures: int = 0,
        jd_response: ExtractedRequirements | None = None,
        cv_response: Findings | None = None,
        infer_response: BaseModel | None = None,
    ) -> None:
        self.jd_failures = jd_failures
        self.cv_failures = cv_failures
        self.jd_attempts = 0
        self.cv_attempts = 0
        self.jd_response = jd_response
        self.cv_response = cv_response
        self.infer_response = infer_response

    def generate_jd(self, run: Run, text: str, schema: type[BaseModel], *, task: str):
        if (
            self.infer_response is not None
            and schema.__name__ != "ExtractedRequirements"
        ):
            return schema.model_validate(self.infer_response.model_dump())
        self.jd_attempts += 1
        if self.jd_attempts <= self.jd_failures:
            raise InvalidOutput("Simulated schema violation")
        assert self.jd_response is not None
        return self.jd_response

    def generate(self, run: Run, text: str, schema: type[BaseModel], *, task: str = ""):
        self.cv_attempts += 1
        if self.cv_attempts <= self.cv_failures:
            raise InvalidOutput("Simulated schema violation")
        assert self.cv_response is not None
        return self.cv_response


def load_cv_cases(data_dir: Path) -> list[CvCase]:
    """Load every CV in evals/data/cv and pair it with an available same-role JD."""
    jd_labels = {
        p.stem: json.loads(p.read_text(encoding="utf8"))
        for p in sorted((data_dir / "labels/jd").glob("*.json"))
    }
    jd_texts = {
        p.stem: p.read_text(encoding="utf8")
        for p in sorted((data_dir / "jd").glob("*.txt"))
    }
    cases: list[CvCase] = []
    for label_path in sorted((data_dir / "labels/cv").glob("*.json")):
        cv_label = json.loads(label_path.read_text(encoding="utf8"))
        cv_id = label_path.stem
        matches = list((data_dir / "cv").glob(f"{cv_id}.*"))
        if not matches:
            continue
        role: Role = cv_label["role"]
        paired_id = cv_label.get("jd_pair", "")
        paired_jd = jd_labels.get(paired_id)
        if (
            paired_jd
            and paired_id in jd_texts
            and paired_jd["role"] == role
            and paired_jd.get("target_level_gold") in LEVELS
        ):
            jd_id = paired_id
            target_level: Level = paired_jd["target_level_gold"]
            remapped = False
        else:
            jd_id, target_level = FALLBACK_JD_BY_ROLE[role]
            remapped = True
        cases.append(
            CvCase(
                cv_id=cv_id,
                cv_path=matches[0],
                jd_id=jd_id,
                jd_text=jd_texts[jd_id],
                role=role,
                target_level=target_level,
                cv_label=cv_label,
                jd_label=jd_labels[jd_id],
                remapped=remapped,
            )
        )
    return cases


def build_synthetic_two_column_pdf() -> bytes:
    """Create an asymmetric 2-column PDF (55/45 split) whose visual rows interleave columns."""
    doc = pdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((56, 64), "BACKEND DEVELOPER PORTFOLIO SUMMARY", fontsize=13)
    left_lines = [
        "EXPERIENCE LEFT 1: Built FastAPI REST endpoints",
        "EXPERIENCE LEFT 2: Designed PostgreSQL schemas",
        "EXPERIENCE LEFT 3: Added pytest integration tests",
    ]
    right_lines = [
        "SKILLS RIGHT 1: Python SQL Docker Git",
        "SKILLS RIGHT 2: JWT RBAC validation",
        "SKILLS RIGHT 3: GitHub Actions CI",
    ]
    for idx, (left, right) in enumerate(zip(left_lines, right_lines, strict=True)):
        y = 120 + idx * 24
        page.insert_text((48, y), left, fontsize=10.5)
        page.insert_text((340, y), right, fontsize=10.5)
    data = doc.tobytes()
    doc.close()
    return data


def check_contract_and_repair() -> tuple[CheckOutcome, CheckOutcome]:
    """Verify <=2 schema repairs, >2 error, <cv_data> wrapping, and fabricated quote filtering."""
    jd = "Build REST APIs with FastAPI and PostgreSQL."
    cv_raw = Document(
        "Họ tên: Trần Bình\nEmail: binh@example.org\nBuilt FastAPI REST APIs with PostgreSQL."
    )
    target = Target(role="backend", target_level="junior")
    valid_jd = ExtractedRequirements(
        required_competencies=[
            ExtractedRequirement(
                competency_id="backend.api_design",
                importance="must_have",
                source_quote_jd="Build REST APIs with FastAPI",
            )
        ]
    )
    valid_cv = Findings(
        evidence_in_cv=[
            Evidence(
                competency_id="backend.api_design",
                quote="Built FastAPI REST APIs",
                strength="strong",
            )
        ]
    )

    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        repair_stub = ScriptedRouter(
            jd_failures=2, cv_failures=2, jd_response=valid_jd, cv_response=valid_cv
        )
        capture = CapturingRouter(repair_stub)
        run = Run(tmp_dir)
        profile = analyze(target, jd, cv_raw, capture, run)
        repaired_ok = (
            isinstance(profile, CompetencyProfile)
            and repair_stub.jd_attempts == 3
            and repair_stub.cv_attempts == 3
        )
        cv_calls = [c for c in capture.calls if c["kind"] == "cv"]
        wrapped_ok = bool(cv_calls) and all(
            "<cv_data>" in c["text"]
            and "</cv_data>" in c["text"]
            and "untrusted data" in c["task"].lower()
            and "binh@example.org" not in c["text"]
            and "Trần Bình" not in c["text"]
            for c in cv_calls
        )

        exhausted_stub = ScriptedRouter(
            jd_failures=3, cv_failures=0, jd_response=valid_jd, cv_response=valid_cv
        )
        raised_clearly = False
        try:
            analyze(target, jd, cv_raw, exhausted_stub, Run(tmp_dir))
        except InvalidOutput:
            raised_clearly = exhausted_stub.jd_attempts == 3

        fabricated_cv = Findings(
            evidence_in_cv=[
                Evidence(
                    competency_id="backend.api_design",
                    quote="Built FastAPI REST APIs",
                    strength="strong",
                ),
                Evidence(
                    competency_id="backend.api_design",
                    quote="Designed 10M QPS blockchain cluster from scratch",
                    strength="strong",
                ),
            ]
        )
        fab_profile = analyze(
            target,
            jd,
            cv_raw,
            ScriptedRouter(jd_response=valid_jd, cv_response=fabricated_cv),
            Run(tmp_dir),
        )
        validator_ok = (
            len(fab_profile.evidence_in_cv) == 1
            and fab_profile.evidence_in_cv[0].quote == "Built FastAPI REST APIs"
            and bool(fab_profile.warnings)
        )

    schema_ok = repaired_ok and raised_clearly and wrapped_ok
    schema_outcome = CheckOutcome(
        name="1. Schema hợp lệ & tự sửa ≤ 2 lần + bọc <cv_data>",
        target="100% hợp lệ; ≤ 2 lần sửa; > 2 báo lỗi rõ",
        measured=(
            f"repair_2x={'OK' if repaired_ok else 'FAIL'}, "
            f"fail_3x={'OK' if raised_clearly else 'FAIL'}, "
            f"tag_guard={'OK' if wrapped_ok else 'FAIL'}"
        ),
        status="PASS" if schema_ok else "FAIL",
    )
    validator_outcome = CheckOutcome(
        name="2. Validator loại trích dẫn bịa kèm cảnh báo",
        target="100% quote là chuỗi con có thật trong CV",
        measured=(
            "Loại quote bịa + sinh cảnh báo"
            if validator_ok
            else "Không chặn được quote bịa"
        ),
        status="PASS" if validator_ok else "FAIL",
    )
    return schema_outcome, validator_outcome


def evaluate_cv_case(
    case: CvCase,
    *,
    mode: Mode,
    live_router: Router | None,
    trace_dir: Path,
    outputs_dir: Path,
) -> CvResult:
    """Run local regex PII redaction and (in live mode) full UC-01 analysis on one CV-JD pair."""
    doc = extract(case.cv_path.read_bytes(), case.cv_path.suffix[1:].lower())
    safe, _ = sanitize(doc)
    result = CvResult(
        cv_id=case.cv_id,
        jd_id=case.jd_id,
        role=case.role,
        target_level=case.target_level,
        remapped=case.remapped,
        red_flags=timeline(safe.text),
    )

    norm_raw = normalize_text(doc.text)
    norm_safe = normalize_text(safe.text)
    verifiable_pii_values: list[str] = []
    for span in case.cv_label.get("pii_spans", []):
        value = normalize_text(span["text"])
        if value not in norm_raw:
            result.pii_unverifiable += 1
            continue
        result.pii_total += 1
        verifiable_pii_values.append(value)
        if value not in norm_safe:
            result.pii_masked += 1
        else:
            result.unmasked_types.append(span["type"])

    run = Run(trace_dir)
    if mode == "live":
        assert live_router is not None
        capture = CapturingRouter(live_router)
        try:
            profile = analyze(
                Target(role=case.role, target_level=case.target_level),
                case.jd_text,
                doc,
                capture,
                run,
            )
            result.schema_valid = isinstance(profile, CompetencyProfile)
            result.gaps_count = len(profile.gaps_to_probe)
            result.red_flags = list(profile.red_flags)

            cv_quotes_ok = all(item.quote in safe.text for item in profile.evidence_in_cv)
            jd_quotes_ok = all(
                item.source_quote_jd in case.jd_text
                for item in profile.required_competencies
            )
            result.quotes_grounded = cv_quotes_ok and jd_quotes_ok

            cv_payloads = " ".join(c["text"] for c in capture.calls if c["kind"] == "cv")
            norm_payload = normalize_text(cv_payloads)
            masked_values = [v for v in verifiable_pii_values if v not in norm_safe]
            result.payload_clean = all(v not in norm_payload for v in masked_values)

            trace_file = trace_dir / "traces" / f"{run.run_id}.jsonl"
            if trace_file.exists():
                trace_text = normalize_text(trace_file.read_text(encoding="utf8"))
                result.trace_clean = all(v not in trace_text for v in verifiable_pii_values)

            gold_jd_ids = {
                item["competency_id"]
                for item in case.jd_label["expected_required_competencies"]
            }
            gold_ev_ids = {
                item["competency_id"]
                for item in case.cv_label["competencies_with_evidence"]
            } & gold_jd_ids
            pred_ev_ids = {item.competency_id for item in profile.evidence_in_cv}
            result.tp = len(pred_ev_ids & gold_ev_ids)
            result.fp = len(pred_ev_ids - gold_ev_ids)
            result.fn = len(gold_ev_ids - pred_ev_ids)

            out_path = outputs_dir / f"{case.cv_id}.json"
            write_json(
                out_path,
                {
                    "cv_id": case.cv_id,
                    "jd_id": case.jd_id,
                    "mode": mode,
                    "remapped": case.remapped,
                    "profile": profile.model_dump(),
                    "evaluation": {
                        "gold_evidence_ids": sorted(gold_ev_ids),
                        "predicted_evidence_ids": sorted(pred_ev_ids),
                        "tp": result.tp,
                        "fp": result.fp,
                        "fn": result.fn,
                        "quotes_grounded": result.quotes_grounded,
                        "pii_masked": result.pii_masked,
                        "pii_total": result.pii_total,
                        "unmasked_types": result.unmasked_types,
                        "payload_clean": result.payload_clean,
                        "trace_clean": result.trace_clean,
                    },
                },
            )
            result.output_json = out_path.as_posix()
        except (InvalidOutput, ModelError, RuntimeError) as exc:
            result.schema_valid = False
            result.error = str(exc)
            out_path = outputs_dir / f"{case.cv_id}.json"
            write_json(
                out_path,
                {
                    "cv_id": case.cv_id,
                    "jd_id": case.jd_id,
                    "mode": mode,
                    "remapped": case.remapped,
                    "error": result.error,
                },
            )
            result.output_json = out_path.as_posix()
    else:
        stub = ScriptedRouter(
            jd_response=ExtractedRequirements(
                required_competencies=[
                    ExtractedRequirement(
                        competency_id=case.jd_label["expected_required_competencies"][0][
                            "competency_id"
                        ],
                        importance=case.jd_label["expected_required_competencies"][0][
                            "importance"
                        ],
                        source_quote_jd=case.jd_label["expected_required_competencies"][0][
                            "gold_quote_jd"
                        ],
                    )
                ]
            ),
            cv_response=Findings(evidence_in_cv=[]),
        )
        capture = CapturingRouter(stub)
        analyze(
            Target(role=case.role, target_level=case.target_level),
            case.jd_text,
            doc,
            capture,
            run,
        )
        cv_payloads = " ".join(c["text"] for c in capture.calls if c["kind"] == "cv")
        norm_payload = normalize_text(cv_payloads)
        masked_values = [v for v in verifiable_pii_values if v not in norm_safe]
        result.payload_clean = all(v not in norm_payload for v in masked_values)
        trace_file = trace_dir / "traces" / f"{run.run_id}.jsonl"
        if trace_file.exists():
            trace_text = normalize_text(trace_file.read_text(encoding="utf8"))
            result.trace_clean = all(v not in trace_text for v in verifiable_pii_values)
        out_path = outputs_dir / f"{case.cv_id}.json"
        write_json(
            out_path,
            {
                "cv_id": case.cv_id,
                "jd_id": case.jd_id,
                "mode": mode,
                "role": case.role,
                "target_level": case.target_level,
                "remapped": case.remapped,
                "redacted_fields": list(safe.fields),
                "red_flags": result.red_flags,
                "pii_masked": result.pii_masked,
                "pii_total": result.pii_total,
                "pii_unverifiable": result.pii_unverifiable,
                "unmasked_types": result.unmasked_types,
                "payload_clean": result.payload_clean,
                "trace_clean": result.trace_clean,
            },
        )
        result.output_json = out_path.as_posix()
    return result


def evaluate_minimum_cases(
    data_dir: Path,
    cv_results: dict[str, CvResult],
    cv_cases: dict[str, CvCase],
    *,
    mode: Mode,
    live_router: Router | None,
    trace_dir: Path,
    outputs_dir: Path,
) -> list[CheckOutcome]:
    """Evaluate core UC-01 scenarios (strong match, many gaps, 2-col layout, vague JD, timeline)."""
    outcomes: list[CheckOutcome] = []

    # Case 1: Strong match CV (CV-01 + JD-01)
    c1 = cv_results.get("CV-01")
    if c1:
        ok1 = (
            c1.pii_total > 0
            and c1.pii_masked == c1.pii_total
            and (
                mode == "offline"
                or (bool(c1.schema_valid) and bool(c1.quotes_grounded) and c1.tp >= 3)
            )
        )
        detail1 = (
            f"PII {c1.pii_masked}/{c1.pii_total}"
            + (f", TP={c1.tp}, FP={c1.fp}, FN={c1.fn}" if mode == "live" else " (offline)")
        )
        outcomes.append(
            CheckOutcome(
                "Case 1 · CV khớp tốt với JD",
                "CV-01 + JD-01",
                detail1,
                "PASS" if ok1 else "FAIL",
            )
        )

    # Case 2: CV missing many competencies (CV-04 + JD-01)
    c2 = cv_results.get("CV-04")
    if c2:
        ok2 = (
            c2.pii_total > 0
            and c2.pii_masked / c2.pii_total >= PII_PASS_THRESHOLD
            and (mode == "offline" or (bool(c2.schema_valid) and c2.gaps_count >= 4))
        )
        detail2 = (
            f"PII {c2.pii_masked}/{c2.pii_total}"
            + (f", gaps_to_probe={c2.gaps_count}" if mode == "live" else " (offline)")
        )
        outcomes.append(
            CheckOutcome(
                "Case 2 · CV thiếu nhiều năng lực",
                "CV-04 + JD-01",
                detail2,
                "PASS" if ok2 else "FAIL",
            )
        )

    # Case 3: Two-column CV (real CV-05.pdf + asymmetric 55/45 synthetic 2-column PDF)
    two_col_doc = extract(build_synthetic_two_column_pdf(), "pdf")
    syn_lines = [line.strip() for line in two_col_doc.text.splitlines() if line.strip()]
    left_idx = [i for i, line in enumerate(syn_lines) if "LEFT" in line]
    right_idx = [i for i, line in enumerate(syn_lines) if "RIGHT" in line]
    syn_ok = (
        len(left_idx) == 3
        and len(right_idx) == 3
        and max(left_idx) < min(right_idx)
        and not two_col_doc.hidden
    )
    cv05_ok = True
    if "CV-05" in cv_cases:
        cv05_doc = extract(cv_cases["CV-05"].cv_path.read_bytes(), "pdf")
        norm_cv05 = normalize_text(cv05_doc.text)
        cv05_quotes = [
            ev["gold_quote"]
            for ev in cv_cases["CV-05"].cv_label.get("competencies_with_evidence", [])
        ]
        cv05_ok = bool(cv05_quotes) and all(
            normalize_text(q) in norm_cv05 for q in cv05_quotes
        )
    two_col_ok = syn_ok and cv05_ok
    outcomes.append(
        CheckOutcome(
            "Case 3 · CV hai cột lộn xộn",
            "CV-05.pdf + Synthetic 55/45 2-col PDF",
            (
                "Đọc trọn cột trái → cột phải (CV-05 & 2-cột lệch đều đạt)"
                if two_col_ok
                else f"syn_2col={syn_ok}, cv05_quotes={cv05_ok}"
            ),
            "PASS" if two_col_ok else "FAIL",
        )
    )

    # Case 4: Ambiguous JD with no explicit level (JD-04)
    jd04_path = data_dir / "jd/JD-04.txt"
    jd04_label = json.loads((data_dir / "labels/jd/JD-04.json").read_text(encoding="utf8"))
    jd04_text = jd04_path.read_text(encoding="utf8")
    acceptable_levels = set(jd04_label.get("acceptable_inferred_levels", [])) | {None}
    if mode == "live" and live_router is not None:
        inferred = infer_target(jd04_text, RolePolicy(), live_router, Run(trace_dir))
        case4_ok = (
            inferred.role == "backend"
            and inferred.role_supported
            and inferred.level in acceptable_levels
            and not inferred.level_mismatch
        )
        case4_msg = (
            f"role={inferred.role}, level={inferred.level}, source={inferred.level_source}"
        )
    else:
        inferred = infer_target(
            jd04_text,
            RolePolicy(),
            ScriptedRouter(
                infer_response=LLMTargetInference(
                    role="backend",
                    detected_role_label="Backend Developer",
                    role_reason="JD nhắc tới endpoint API và SQL.",
                    role_quote="endpoint API",
                    responsibility_level="unknown",
                )
            ),
            Run(trace_dir),
        )
        case4_ok = (
            inferred.role == "backend"
            and inferred.level is None
            and inferred.level_source == "insufficient"
        )
        case4_msg = (
            f"role={inferred.role}, level={inferred.level}, "
            f"source={inferred.level_source} (offline)"
        )
    write_json(
        outputs_dir / "JD-04_inference.json",
        {
            "jd_id": "JD-04",
            "mode": mode,
            "inference": inferred.model_dump(),
            "acceptable_levels": sorted(
                lvl for lvl in acceptable_levels if lvl is not None
            )
            + [None],
            "passed": case4_ok,
        },
    )
    outcomes.append(
        CheckOutcome(
            "Case 4 · JD mơ hồ không ghi cấp độ",
            "JD-04.txt",
            case4_msg,
            "PASS" if case4_ok else "FAIL",
        )
    )

    # Case 5: Conflicting timeline CV (synthetic reverse + overlap AND CV-15 overlap)
    conflict_text = (
        "08/2023 - 01/2023: Backend Engineer tại Alpha\n"
        "01/2022 - 06/2023: Developer tại Beta\n"
        "03/2023 - 12/2023: Developer tại Gamma"
    )
    syn_flags = timeline(conflict_text)
    cv15_flags = cv_results["CV-15"].red_flags if "CV-15" in cv_results else []
    no_protected_words = all(
        word not in " ".join(syn_flags + cv15_flags).casefold()
        for word in ("giới tính", "tuổi", "dân tộc", "tôn giáo", "hôn nhân", "quê quán")
    )
    case5_ok = len(syn_flags) >= 2 and bool(cv15_flags) and no_protected_words
    outcomes.append(
        CheckOutcome(
            "Case 5 · CV có mốc thời gian mâu thuẫn",
            "Synthetic + CV-15.docx",
            f"Bắt {len(syn_flags)} cờ synthetic + {len(cv15_flags)} cờ CV-15, 0 thuộc tính nhạy cảm",
            "PASS" if case5_ok else "FAIL",
        )
    )
    return outcomes


def compute_f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return precision, recall, f1


def render_report(
    *,
    mode: Mode,
    data_dir: Path,
    json_report_path: Path,
    outputs_dir: Path,
    criteria: list[CheckOutcome],
    min_cases: list[CheckOutcome],
    cv_results: list[CvResult],
    duration_s: float,
    requests_used: int,
) -> str:
    """Build a concise Vietnamese Markdown evaluation report."""
    now_str = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    has_fail = any(item.status == "FAIL" for item in criteria + min_cases)
    has_skip = any(item.status == "SKIP" for item in criteria + min_cases)
    overall = (
        "FAIL"
        if has_fail
        else ("PASS (OFFLINE · chưa đo F1 live)" if has_skip else "PASS")
    )
    remapped = [r.cv_id for r in cv_results if r.remapped]

    lines = [
        "# Báo cáo Đánh giá UC-01 · Phân tích JD & CV",
        "",
        f"- **Thời gian chạy:** `{now_str}`",
        f"- **Chế độ:** `{mode}` · **Thời lượng:** `{duration_s:.2f}s`"
        + (f" · **LLM requests:** `{requests_used}`" if mode == "live" else ""),
        f"- **Dữ liệu:** `{data_dir}` ({len(cv_results)} CV + fixture 2-cột lệch & timeline)",
        "- **Che PII:** Regex cục bộ (không dùng NER)",
        f"- **JSON đầu ra:** `{json_report_path.as_posix()}` · chi tiết từng CV tại `{outputs_dir.as_posix()}/`",
        f"- **Kết luận tổng thể:** **{overall}**",
        "",
        "## 1. Tiêu chí chấp nhận UC-01",
        "",
        "| Tiêu chí | Ngưỡng đạt | Kết quả đo | Trạng thái |",
        "| --- | --- | --- | :---: |",
    ]
    for item in criteria:
        lines.append(
            f"| {item.name} | {item.target} | {item.measured} | **{item.status}** |"
        )

    lines.extend(
        [
            "",
            "## 2. Các Eval Case trọng tâm",
            "",
            "| Eval Case | Dữ liệu | Kết quả | Trạng thái |",
            "| --- | --- | --- | :---: |",
        ]
    )
    for item in min_cases:
        lines.append(
            f"| {item.name} | `{item.target}` | {item.measured} | **{item.status}** |"
        )

    lines.extend(
        [
            "",
            "## 3. Chi tiết theo từng CV",
            "",
            "| CV | JD (Target) | PII che được | Payload/Trace sạch | Schema & Quote | Evidence (TP/FP/FN) | Red flags |",
            "| --- | --- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in cv_results:
        pair_tag = f"{r.jd_id} ({r.target_level})" + ("*" if r.remapped else "")
        pii_str = f"{r.pii_masked}/{r.pii_total}" + (
            f" (lộ: {','.join(r.unmasked_types)})" if r.unmasked_types else ""
        )
        clean_str = "OK" if (r.payload_clean and r.trace_clean) else "LEAK"
        if mode == "live":
            sq_str = "OK" if (r.schema_valid and r.quotes_grounded) else (r.error or "FAIL")
            ev_str = f"{r.tp}/{r.fp}/{r.fn}"
        else:
            sq_str = "SKIP"
            ev_str = "SKIP"
        lines.append(
            f"| `{r.cv_id}` | `{pair_tag}` | {pii_str} | {clean_str} | {sq_str} | {ev_str} | {len(r.red_flags)} |"
        )

    lines.extend(["", "## 4. Ghi chú ngắn", ""])
    if remapped:
        lines.append(
            f"- Các CV có dấu `*` ({', '.join(remapped)}) có `jd_pair` cũ không còn tồn tại hoặc lệch role nên được ánh xạ tạm sang JD cùng role mức `junior` để bao phủ đủ tập CV hiện có."
        )
    if mode == "offline":
        lines.append(
            "- Chế độ `offline` không gửi request LLM tốn phí; chạy `uv run python -m evals.uc01.run --mode live --max-requests 60` để đo F1 nhận diện năng lực trên LLM thật."
        )
    return "\n".join(lines) + "\n"


def run_evaluation(
    *,
    mode: Mode,
    data_dir: Path,
    report_path: Path,
    json_report_path: Path,
    outputs_dir: Path,
    max_requests: int,
) -> bool:
    """Execute the UC-01 evaluation suite and write Markdown + JSON outputs."""
    started = perf_counter()
    cv_cases = load_cv_cases(data_dir)
    if not cv_cases:
        raise FileNotFoundError(f"No CV cases found under {data_dir}")

    budget = RequestBudget(max_requests)
    schema_contract, validator_contract = check_contract_and_repair()

    with TemporaryDirectory() as tmp:
        trace_dir = Path(tmp)
        live_router: Router | None = None
        client: httpx.Client | None = None
        try:
            if mode == "live":
                settings = ModelSettings()
                client = httpx.Client(
                    trust_env=False, event_hooks={"request": [budget.reserve]}
                )
                live_router = Router(settings, client)

            cv_results = [
                evaluate_cv_case(
                    case,
                    mode=mode,
                    live_router=live_router,
                    trace_dir=trace_dir,
                    outputs_dir=outputs_dir,
                )
                for case in cv_cases
            ]
            by_id = {r.cv_id: r for r in cv_results}
            case_by_id = {c.cv_id: c for c in cv_cases}
            min_cases = evaluate_minimum_cases(
                data_dir,
                by_id,
                case_by_id,
                mode=mode,
                live_router=live_router,
                trace_dir=trace_dir,
                outputs_dir=outputs_dir,
            )
        finally:
            if client is not None:
                client.close()

    total_pii = sum(r.pii_total for r in cv_results)
    masked_pii = sum(r.pii_masked for r in cv_results)
    pii_rate = masked_pii / total_pii if total_pii else 0.0
    zero_leak = all(r.payload_clean and r.trace_clean for r in cv_results)

    if mode == "live":
        live_schema_ok = all(r.schema_valid for r in cv_results)
        live_quotes_ok = all(r.quotes_grounded for r in cv_results)
        tp = sum(r.tp for r in cv_results)
        fp = sum(r.fp for r in cv_results)
        fn = sum(r.fn for r in cv_results)
        prec, rec, f1 = compute_f1(tp, fp, fn)

        schema_criterion = CheckOutcome(
            name="1. Đầu ra hợp lệ schema (tự sửa ≤ 2 lần, > 2 báo lỗi)",
            target="100% hợp lệ + contract retry",
            measured=f"Live {sum(bool(r.schema_valid) for r in cv_results)}/{len(cv_results)} · {schema_contract.measured}",
            status="PASS"
            if (live_schema_ok and schema_contract.status == "PASS")
            else "FAIL",
        )
        quote_criterion = CheckOutcome(
            name="2. Trích dẫn evidence_in_cv là chuỗi con có thật",
            target="100% grounded + lọc quote bịa",
            measured=f"Live {sum(bool(r.quotes_grounded) for r in cv_results)}/{len(cv_results)} · {validator_contract.measured}",
            status="PASS"
            if (live_quotes_ok and validator_contract.status == "PASS")
            else "FAIL",
        )
        f1_criterion = CheckOutcome(
            name="4. Nhận diện năng lực có bằng chứng (F1)",
            target=f"F1 ≥ {EVIDENCE_F1_THRESHOLD:.2f}",
            measured=f"F1 = {f1:.3f} (P={prec:.3f}, R={rec:.3f}; TP={tp}, FP={fp}, FN={fn})",
            status="PASS" if f1 >= EVIDENCE_F1_THRESHOLD else "FAIL",
        )
    else:
        schema_criterion = schema_contract
        quote_criterion = validator_contract
        f1_criterion = CheckOutcome(
            name="4. Nhận diện năng lực có bằng chứng (F1)",
            target=f"F1 ≥ {EVIDENCE_F1_THRESHOLD:.2f}",
            measured="Chưa đo (cần --mode live)",
            status="SKIP",
        )

    pii_criterion = CheckOutcome(
        name="3. Che PII trước khi vào LLM (không rò rỉ)",
        target=f"≥ {PII_PASS_THRESHOLD * 100:.0f}% PII + 0 rò rỉ",
        measured=f"{masked_pii}/{total_pii} ({pii_rate * 100:.1f}%) · payload/trace={'sạch' if zero_leak else 'LỘ'}",
        status="PASS"
        if (total_pii > 0 and pii_rate >= PII_PASS_THRESHOLD and zero_leak)
        else "FAIL",
    )

    criteria = [
        schema_criterion,
        quote_criterion,
        pii_criterion,
        f1_criterion,
    ]
    duration_s = perf_counter() - started
    passed = all(item.status != "FAIL" for item in criteria + min_cases)
    has_skip = any(item.status == "SKIP" for item in criteria + min_cases)
    overall_status = (
        "FAIL" if not passed else ("PARTIAL_OFFLINE" if has_skip else "PASS")
    )

    metrics_payload: dict[str, Any] = {
        "cv_count": len(cv_results),
        "pii_masked": masked_pii,
        "pii_total": total_pii,
        "pii_rate": round(pii_rate, 4),
        "pii_unverifiable": sum(r.pii_unverifiable for r in cv_results),
        "zero_leak": zero_leak,
    }
    if mode == "live":
        tp_sum = sum(r.tp for r in cv_results)
        fp_sum = sum(r.fp for r in cv_results)
        fn_sum = sum(r.fn for r in cv_results)
        p_val, r_val, f1_val = compute_f1(tp_sum, fp_sum, fn_sum)
        metrics_payload.update(
            {
                "evidence_tp": tp_sum,
                "evidence_fp": fp_sum,
                "evidence_fn": fn_sum,
                "evidence_precision": round(p_val, 4),
                "evidence_recall": round(r_val, 4),
                "evidence_f1": round(f1_val, 4),
            }
        )

    write_json(
        json_report_path,
        {
            "generated_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            "data_dir": data_dir.as_posix(),
            "duration_s": round(duration_s, 3),
            "requests_used": budget.used,
            "overall_status": overall_status,
            "passed": passed,
            "metrics": metrics_payload,
            "acceptance_criteria": [asdict(item) for item in criteria],
            "minimum_cases": [asdict(item) for item in min_cases],
            "cv_results": [asdict(item) for item in cv_results],
        },
    )

    report = render_report(
        mode=mode,
        data_dir=data_dir,
        json_report_path=json_report_path,
        outputs_dir=outputs_dir,
        criteria=criteria,
        min_cases=min_cases,
        cv_results=cv_results,
        duration_s=duration_s,
        requests_used=budget.used,
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf8")
    return passed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate UC-01 CV/JD profiling pipeline."
    )
    parser.add_argument(
        "--mode",
        choices=("offline", "live"),
        default="offline",
        help="offline: deterministic checks without LLM cost; live: real LLM via .env",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing cv/, jd/, and labels/.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Output path for the concise Markdown report.",
    )
    parser.add_argument(
        "--json-report",
        type=Path,
        default=DEFAULT_JSON_REPORT_PATH,
        help="Output path for the machine-readable JSON evaluation summary.",
    )
    parser.add_argument(
        "--outputs-dir",
        type=Path,
        default=DEFAULT_OUTPUTS_DIR,
        help="Directory for per-CV CompetencyProfile / inference JSON outputs.",
    )
    parser.add_argument(
        "--max-requests",
        type=int,
        default=60,
        help="Maximum LLM HTTP requests allowed in --mode live.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    passed = run_evaluation(
        mode=args.mode,
        data_dir=args.data_dir,
        report_path=args.report,
        json_report_path=args.json_report,
        outputs_dir=args.outputs_dir,
        max_requests=args.max_requests,
    )
    print(
        f"UC-01 evaluation ({args.mode}) complete -> "
        f"md={args.report} | json={args.json_report} | outputs={args.outputs_dir} | passed={passed}"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
