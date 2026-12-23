---
name: mocktrics-feature
description: Implement new or intentionally changed Mocktrics behavior, including CLI, API or workflow features. Use for implementation requests, excluding planning alone and regression fixes.
---

# Deliver one observable change

1. Read the root AGENTS.md and the relevant section of docs/architecture.md. Identify the caller, input, expected output and failure behavior. Ask the user about unresolved requirements before encoding them.
2. Trace an existing entry point to its tests. Choose the smallest change that demonstrates the requested outcome. Add only the boundaries the feature needs.
3. Write a focused acceptance test with a concrete input and expected result. For model calls, inject a deterministic response and check what the caller receives.
4. Implement the behavior. Keep transport conversion at the edge and isolate external calls. Exercise the important invalid input or failure path when applicable.
5. Follow the root verification guidance. Update usage examples for changed interfaces and report which acceptance cases passed.
