"""Grade a curated gold answer using all three council perspectives."""

from pathlib import Path
from uuid import uuid4

import httpx

from mocktrics.api.council import PERSPECTIVES, CouncilRun
from mocktrics.api.grading import extract_evidence
from mocktrics.council.service import convene
from mocktrics.grading.service import grade
from mocktrics.integrations.router import Router


def trial(case, lookup, settings, directory: Path):
    session = uuid4()
    plan, turn = case

    def evaluate(role, scoped, turns, prior, call):
        run = CouncilRun(directory, session, call.run_id, call.costs)
        perspective = PERSPECTIVES[role]
        if prior:
            perspective += " Recheck your own disputed assessment once. Support or revise each claim using verbatim evidence."
        with httpx.Client(trust_env=False) as client:
            router = Router(settings, client)

            def extract(data):
                return extract_evidence(router, run, data, perspective, prior)

            return grade(scoped, turns, lookup, extract, trusted_gold=True).scores[0]

    return convene(plan, [turn], evaluate, trusted_gold=True)
