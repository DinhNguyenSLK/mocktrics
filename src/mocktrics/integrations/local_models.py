"""Serialize cold starts because Transformers temporarily changes torch initialization globally."""

from threading import Lock

model_loading = Lock()
