# Interview practice

Follow [workspace setup](workspace.md) before opening the app. Registration creates a candidate account in PostgreSQL. It cannot grant admin access. Existing administrators sign in with their current accounts.

## Candidate

1. Open [registration](http://localhost:3000/register). Enter a name, email and password of 12 to 128 characters. On first sign-in, choose a target role and level. Returning candidates without a saved level confirm their existing role and choose a level.
2. Open [practice](http://localhost:3000/practice). For manual practice (without CV/JD) or [quick practice](http://localhost:3000/quick-practice), select a position, level, duration and any subset of competencies. For personalization, provide a JD and upload a CV, review and optionally edit the JD-inferred role and level on the confirmation screen, complete [profile analysis](profiling.md), then adjust the competencies and duration. Toggle optional coding by difficulty (`easy`, `medium`, `hard`); its time budget is allocated inside the chosen total duration. Review the live plan preview (competency list, question counts and time allocation) and data processing notice before consenting.
3. Participate in the live chatbot interview led by the AI Interviewer (greeting → oral Q&A with CV/JD-personalized follow-ups → interactive **Bài tập code** modal when coding is enabled, followed by 3 code-explanation questions in chat → optional `easy` recovery questions for skipped competencies if time remains). Manual question/section switching is disabled during live sessions.
4. End the interview and choose single grading or council review. You can then request the other method for the same interview. Switch between saved reports without grading again. When both exist, the session opens with the council report and counts once on the dashboard. Expand **Xem câu trả lời mẫu** below each question’s feedback to review its sample answer. Each answer opens independently.

The [Coaching & long-term memory workflow](coaching_memory_diagram.html) shows how Mocktrics generates grounded per-answer feedback, STAR sample answers, and cross-session memory updates during grading. The model receives the role, level, eligible masked replies for that question, verified excerpts and learning points. It is asked to keep accurate details, correct mistakes and distinguish hypothetical examples from real experience. If no model is available or the draft fails validation, the report uses a structured practice outline. Opening a saved answer does not run the model again.

Return to [history](http://localhost:3000/history) to reopen your own sessions and feedback within the retention period. Model-based analysis and grading require a configured provider and may incur charges.

## Goals and long-term memory

Edit the default position and level on the [dashboard](http://localhost:3000/dashboard). Practice, quick drills, job creation and CV analysis start with these defaults. A saved job or explicit practice link takes precedence. Local changes affect only the current task. If the target is disabled for CV analysis, choose an enabled role for that analysis.

`PUT /api/practice/memory` accepts only `target_role` and `target_level`. The dashboard displays the active role's plan from `improvement_plans`. Grading replaces only the plan for the practiced role. The last score below 4 out of 5 for a competency makes it a priority until a later score reaches 4 or higher. Manual question selection changes the scope of one session without editing memory.

Existing plans are associated with their saved role. Both positions share the memory retention period. Deleting memory or reaching expiry clears goals, scores and plans and prompts for a new goal on the next workspace load.

## Administrator

Use [candidate accounts](http://localhost:3000/admin/candidates) to search by name or email, rename a candidate or toggle access. Locking revokes existing sessions. Admins cannot access practice or personal history. Only admins can list and patch candidate accounts at `/api/admin/candidates` and `/api/admin/candidates/{id}`. Updates require the current version and a name or active flag.

Questions use `easy`, `medium` or `hard` difficulty. Candidates at either level share the question pool for their role. Profile expectations and coding tasks retain their levels. The original source filenames and IDs remain stable for grading references.

Open [questions](http://localhost:3000/questions) and select a question. Use the editor to inspect expected signals, edit the question and metadata, or confirm removal. Use [rubrics](http://localhost:3000/rubrics) to review and update scoring criteria. Keep stable identities intact. If another admin publishes first, reload and reapply changes to the latest edition.

Each save appends a complete edition. Removal excludes the question from future practice while older editions remain available to sessions that already reference them. Keyword browsing and new practice sessions use published content. Semantic ranking uses the separately indexed source corpus and can lag behind edits.

## Operations

Seed editions once from the indexed public and grading corpora using the owner connection. On upgrade, run `uv run python -m mocktrics.knowledge.setup_editions` before restarting the API. It updates indexed metadata and appends a converted bank revision when needed. Historical editions remain intact. Keep the editor password distinct from the owner and reader credentials. The editor can insert into both edition tables. The grading reader supplies confidential records for authorized editing and grading. Never distribute database credentials to browsers.

Back up the account database, both knowledge schemas and interview runtime together. Restoring only the runtime can leave references to unavailable editions. Legacy recruiter accounts cannot sign in. Recruitment and invitation APIs are disabled and their historical data remains stored.
