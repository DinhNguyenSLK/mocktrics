---
name: mocktrics-review
description: Review a Mocktrics diff or pull request for actionable defects, regressions and missing verification. Use for assessment without edits unless fixes are explicitly requested.
---

# Review a change

1. Read AGENTS.md and identify the requested comparison. For local work inspect staged, unstaged and relevant untracked files. For a branch compare against the requested base. Ask if scope is ambiguous.
2. Trace changed behavior through callers, tests and configuration. Check error handling, leaked data, blocking calls in async code, graph termination and repeated side effects where relevant.
3. Verify each candidate with a concrete trigger and consequence. Use safe focused tests when helpful. Distinguish introduced defects from pre-existing issues. Skip speculative concerns and style preferences.
4. Lead with findings ordered by impact. Give the file and line, failing scenario, consequence and smallest useful correction. State when no actionable defects were found. List tests run and gaps. Keep the working tree intact during review.
