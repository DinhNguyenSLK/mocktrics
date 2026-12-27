# UC-01 • JD and CV analysis

## Local setup

Follow [workspace setup](workspace.md) on the host. Run `uv sync --locked --extra rag` and keep the extra enabled when launching the API. Configure `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `FLIGHT_MODEL` locally as in [.env.example](../.env.example). The API user needs a cached `Horizon-Labs/pii-redactor-small` snapshot with tokenizer, configuration and safetensors weights in the Hugging Face cache. NER runs locally on CPU. Missing weights block analysis. This phase does not configure profiling in Docker.

Open [Phân tích JD & CV](http://localhost:3000/profiles) as a candidate. Use authorized synthetic examples. The browser clears inputs on success and discards the result on leaving the page. Mocktrics writes only model metadata to traces. The JD is sent to 9Router without PII masking. Only the CV is masked. Review provider retention separately. Pattern matching and NER can miss identifiers.

## Contract

Both analysis endpoints require a candidate cookie and the configured origin. Send JSON with Content-Length.

- Admins manage Backend and Frontend under [Interview Agent](http://localhost:3000/admin/agent). GET and PUT `/api/admin/profile-roles` read and replace the descriptions, literal keywords and enabled flags in the runtime SQLite database. These settings apply to profile analysis only.
- `GET /api/profiles/roles` returns enabled roles and their descriptions and keywords for the selection form. The candidate must select a role and level before entering a JD or uploading a CV. No classifier runs.
- `POST /api/profiles` requires `role`, `target_level`, a JD (`jd` text or saved `job_id`) and a CV (`format` + standard base64 `cv`, or saved `cv_id`). Only the validated [CompetencyProfile](../src/mocktrics/profiling/models.py) is returned. One analysis may run per API worker. Each model step has one initial attempt and at most two schema corrections. HTTP and transport errors stop immediately.
- Candidate vault endpoints store owner-scoped physical files under `MOCKTRICS_RUNTIME_DIR/profile_files/<owner>/` with SQLite metadata and retention expiry in `candidate_profiles.sqlite3`: `GET /api/profiles/library`, `POST /api/profiles/cvs` (PDF only), `GET /api/profiles/cvs/{cv_id}/file`, `DELETE /api/profiles/cvs/{cv_id}`, `POST /api/profiles/jobs` (TXT or PDF, no heuristic match scoring), `GET /api/profiles/jobs/{job_id}/file`, and `DELETE /api/profiles/jobs/{job_id}`.
- Limits are 20,000 JD characters, 5 MiB per CV, 20 pages, 50,000 extracted characters and 20 MiB expanded DOCX. DOCX uses page metadata and breaks. Exact automatic pagination requires a renderer. Scans need a text layer. Column ordering, hidden text checks, injection detection and timeline checks are heuristic. Review warnings with a human.
- Authentication and origin failures use 401 and 403. Oversized envelopes use 413, unsupported content types 415 and invalid documents or targets 422. Invalid model output uses 502. Busy or unavailable dependencies use 503.

## Verification

Run `uv run python -m evals.run` for required role and level checks and disabled role coverage.

Run `uv run --extra rag pytest tests/profiling`. Cases cover matching evidence, missing or weak evidence, columns, missing level, hidden instructions and conflicting dates. Doubles exercise malformed output, unsupported IDs, outage and privacy failures.

Run `uv run --extra rag python -m evals.profiling G:/nhom-42/evals/data` with the legacy synthetic fixtures. The command reads matching labels locally and never calls 9Router. Six CVs qualified. Of 33 PII labels, 32 matched the extracted text and were removed. One social URL was absent from the extraction and counted as a miss (96.97% overall). All three marked attacks were flagged. These checks measure string removal and flags. Competency F1 on 20 labeled CVs remains unverified.
