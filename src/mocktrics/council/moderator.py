"""Deterministic moderation over validated votes. No retrieval or model access."""

from statistics import median

from .models import GRADERS, Consensus, Exchange

DISAGREEMENT = 2


def numeric(events: list[Exchange]) -> list[Exchange]:
    return [e for e in events if e.result and isinstance(e.result.score, int)]


def spread(events: list[Exchange]) -> int | None:
    values = [e.result.score for e in numeric(events)]
    return max(values) - min(values) if len(values) >= 2 else None


def contested(events: list[Exchange]) -> bool:
    return (spread(events) or 0) >= DISAGREEMENT


def summarize(initial: list[Exchange], revisions: list[Exchange]) -> Consensus:
    effective = {event.grader: event for event in initial}
    for event in revisions:
        if not event.error:
            effective[event.grader] = event
    final = list(effective.values())
    votes = numeric(final)
    failed_revision = any(e.error for e in revisions)
    failed = any(e.error for e in final)
    if len(votes) < 2:
        reason = "unavailable" if failed else "insufficient_evidence"
        score = reason
    else:
        score = median(e.result.score for e in votes)
        if contested(final):
            reason = "disagreement"
        elif failed_revision:
            reason = "revision_failed"
        elif len(votes) < len(GRADERS):
            reason = "partial"
        else:
            reason = "resolved" if revisions else "agreement"
    return Consensus(
        competency_id=initial[0].competency_id,
        score=score,
        initial_spread=spread(initial),
        final_spread=spread(final),
        votes=[e.run_id for e in votes],
        reason=reason,
        needs_human_review=failed
        or failed_revision
        or contested(final)
        or 0 < len(votes) < len(GRADERS),
    )


def agreement(groups: list[list[Exchange]]) -> float | None:
    complete = [group for group in groups if len(numeric(group)) == len(GRADERS)]
    if not complete:
        return None
    return sum(not contested(group) for group in complete) / len(complete)
