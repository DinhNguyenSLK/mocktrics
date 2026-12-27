"""Build a competency profile from public frameworks via parallel LangGraph analysis."""

from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router

from .documents import Document, InvalidDocument
from .models import CompetencyProfile
from .privacy import sanitize
from .staging import PreparedRecord
from .target import Target, job_content
from .workflow import run_analyze_graph


def analyze(
    target: Target, jd: str, cv: Document, router: Router, run: Run
) -> CompetencyProfile:
    job, job_flag = job_content(jd)
    candidate, cv_flag = sanitize(cv)
    if not candidate.text:
        raise InvalidDocument
    return run_analyze_graph(
        target,
        cleaned_jd=job,
        jd_injection=job_flag,
        redacted_cv=candidate.text,
        redacted_fields=candidate.fields,
        cv_injection=cv_flag,
        router=router,
        run=run,
    )


def analyze_prepared(
    target: Target, record: PreparedRecord, router: Router, run: Run
) -> CompetencyProfile:
    """Run Step 2 (parallel JD+CV LLM) and Step 3 synthesis from a staged Step 1 record."""
    return run_analyze_graph(
        target,
        cleaned_jd=record.cleaned_jd,
        jd_injection=record.jd_injection,
        redacted_cv=record.redacted_cv,
        redacted_fields=record.redacted_fields,
        cv_injection=record.cv_injection,
        router=router,
        run=run,
    )
