---
name: mocktrics-fix
description: Diagnose and correct a Mocktrics bug, failing test or unexpected result when the intended behavior is already defined. Use for regressions and reproducible failures.
---

# Reproduce and repair a defect

1. Read AGENTS.md. Capture the failing command, smallest safe input, actual result and evidence for the expected result. Ask if the intended behavior is unclear.
2. Reproduce with the locked environment. Separate setup failures from application failures. Replace live providers with controlled responses when isolating a workflow.
3. Trace the first incorrect value across the affected boundary. Add a regression test that fails for that reason where feasible. If reproduction is blocked, state what is missing and distinguish evidence from hypotheses.
4. Fix the cause in the responsible module. Preserve adjacent behavior and existing error contracts. Avoid broad exception handlers or disabling assertions.
5. Rerun the reproducer and related tests, then follow AGENTS.md. Report the cause, before/after evidence and any remaining uncertainty.
