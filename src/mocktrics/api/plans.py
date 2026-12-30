"""Authenticated, stateless interview planning."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from mocktrics.config import ModelSettings, Runtime
from mocktrics.core.trace import Run
from mocktrics.integrations.router import Router
from mocktrics.planning import (
    InterviewPlan,
    InvalidTarget,
    ManualRequest,
    ProfileRequest,
    plan_interview,
)

from . import questions as _questions
from .accounts import require_admin
from .questions import catalog, retrieve_ids, retrieve_ids_batch

router = APIRouter(dependencies=[Depends(require_admin)])


@contextmanager
def _planner_generate() -> Iterator[Callable | None]:
    try:
        settings = ModelSettings()
    except ValidationError:
        yield None
        return
    run = Run(Runtime().mocktrics_runtime_dir)
    with httpx.Client(trust_env=False) as client:
        yield partial(Router(settings, client).generate, run)


@router.post("/plans")
def create_plan(body: ManualRequest | ProfileRequest) -> InterviewPlan:
    bank = catalog()
    batch = retrieve_ids_batch if retrieve_ids is _questions.retrieve_ids else None
    try:
        if isinstance(body, ProfileRequest):
            with _planner_generate() as generate:
                return plan_interview(
                    body,
                    bank.competencies,
                    bank.questions,
                    retrieve_ids,
                    retrieve_batch=batch,
                    generate=generate,
                )
        return plan_interview(
            body,
            bank.competencies,
            bank.questions,
            retrieve_ids,
            retrieve_batch=batch,
        )
    except InvalidTarget as exc:
        raise HTTPException(422, str(exc)) from None
