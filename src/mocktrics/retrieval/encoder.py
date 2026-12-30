"""Pinned local-only Jina retrieval encoder. Load heavy dependencies on demand."""

import math
from functools import cached_property
from typing import Literal

from mocktrics.integrations.local_models import model_loading

MODEL = "jinaai/jina-embeddings-v5-text-nano"
REVISION = "8a7f00aac812071b69403df470f1038ec85f8925"
DIMENSION = 768


def vector_literal(values: list[float]) -> str:
    if (
        len(values) != DIMENSION
        or not all(math.isfinite(v) for v in values)
        or not any(values)
    ):
        raise ValueError("Invalid embedding")
    return "[" + ",".join(map(str, values)) + "]"


class Jina:
    @cached_property
    def model(self):
        with model_loading:
            return self._load_model()

    def _load_model(self):
        from huggingface_hub import snapshot_download
        from transformers import AutoModel

        path = snapshot_download(MODEL, revision=REVISION, local_files_only=True)
        return (
            AutoModel.from_pretrained(
                path,
                local_files_only=True,
                trust_remote_code=True,
                attn_implementation="eager",
            )
            .cpu()
            .eval()
        )

    def encode(
        self, texts: list[str], mode: Literal["document", "query"]
    ) -> list[list[float]]:
        import torch

        model = self.model
        for text in texts:
            tokens = model.tokenizer.encode(f"{mode.title()}: {text}", truncation=False)
            if len(tokens) > model.config.max_position_embeddings:
                raise ValueError("Input exceeds Jina context")
        with torch.inference_mode():
            return model.encode(
                texts=texts, task="retrieval", prompt_name=mode
            ).tolist()
