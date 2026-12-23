---
name: mocktrics-refactor
description: Simplify or reorganize existing Mocktrics code while preserving observable behavior. Use for targeted cleanup, duplication removal and module extraction.
---

# Preserve the contract

1. Read AGENTS.md and docs/architecture.md. Identify the specific maintenance problem and trace imports, callers and tests.
2. Record the baseline. Capture untested behavior at risk with a focused characterization test. Consider CLI output, exception types, response shapes, state updates and external call counts as applicable.
3. Make one coherent change at a time. Give each extracted function a single purpose. Keep public imports and configuration compatible. Stop and ask if the change requires a new product decision.
4. Compare the baseline with the result using the same inputs. Check for new import cycles and import-time side effects. Run the root checks.
5. Explain the simplification and provide evidence of preserved behavior. Report unrelated defects separately.
