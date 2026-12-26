"""Authenticated, stateless interview planning."""

from fastapi import APIRouter, Depends, HTTPException

from mocktrics.planning import (
    InterviewPlan,
    InvalidTarget,
    ManualRequest,
    ProfileRequest,
    plan_interview,
)

from .accounts import require_admin
from .questions import catalog, retrieve_ids

router = APIRouter(dependencies=[Depends(require_admin)])


@router.post("/plans")
def create_plan(body: ManualRequest | ProfileRequest) -> InterviewPlan:
    bank = catalog()
    try:
        return plan_interview(body, bank.competencies, bank.questions, retrieve_ids)
    except InvalidTarget as exc:
        raise HTTPException(422, str(exc)) from None
