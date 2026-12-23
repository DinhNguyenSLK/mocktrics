# UC-01 • JD and CV analysis

## Local setup

Follow [workspace setup](workspace.md) on the host. Run `uv sync --locked --extra rag` and keep the extra enabled when launching the API. Configure `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `FLIGHT_MODEL` locally as in [.env.example](../.env.example). The API user needs a cached `Horizon-Labs/pii-redactor-small` snapshot with tokenizer, configuration and safetensors weights in the Hugging Face cache. NER runs locally on CPU. Missing weights block analysis. This phase does not configure profiling in Docker.

Open [Phân tích JD & CV](http://localhost:3000/profiles) as an Admin or Recruiter. Use authorized synthetic examples. The browser clears inputs on success and discards the result on leaving the page. Mocktrics writes only model metadata to traces. Masked text leaves the machine via 9Router. Review provider retention separately. Pattern matching and NER can miss identifiers.

## Contract

Both endpoints require a staff cookie and the configured origin. Send JSON with Content-Length. See the [workflow contract](../skills/cv-analysis/SKILL.md).

- `POST /api/profiles/target` accepts `jd` and optional `role` and `target_level`. Missing or ambiguous values return null for clarification. Explicit Middle and Senior markers block analysis. Resolution uses keywords and can flag incidental references.
- `POST /api/profiles` repeats target resolution and accepts `format` (pdf or docx) and `cv` (standard base64). Only the validated [CompetencyProfile](../src/mocktrics/profiling/models.py) is returned. One analysis may run per API worker. Each model step has one initial attempt and at most two schema corrections. HTTP and transport errors stop immediately.
- Limits are 20,000 JD characters, 5 MiB per CV, 20 pages, 50,000 extracted characters and 20 MiB expanded DOCX. DOCX uses page metadata and breaks. Exact automatic pagination requires a renderer. Scans need a text layer. Column ordering, hidden text checks, injection detection and timeline checks are heuristic. Review warnings with a human.
- Authentication and origin failures use 401 and 403. Oversized envelopes use 413, unsupported content types 415 and invalid documents or targets 422. Invalid model output uses 502. Busy or unavailable dependencies use 503.

## Verification

Run `uv run --extra rag pytest tests/profiling`. Cases cover matching evidence, missing or weak evidence, columns, missing level, hidden instructions and conflicting dates. Doubles exercise malformed output, unsupported IDs, outage and privacy failures.

Run `uv run --extra rag python -m evals.profiling G:/nhom-42/evals/data` with the legacy synthetic fixtures. The command reads matching labels locally and never calls 9Router. Six CVs qualified. Of 33 PII labels, 32 matched the extracted text and were removed. One social URL was absent from the extraction and counted as a miss (96.97% overall). All three marked attacks were flagged. These checks measure string removal and flags. Competency F1 on 20 labeled CVs remains unverified.
