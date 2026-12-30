"""Run the 4-probe retrieval smoke check via `python -m evals.retrieval`."""

import json

from mocktrics.retrieval.encoder import Jina
from mocktrics.retrieval.postgres import Database

from .probes import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(Database(), Jina())))
