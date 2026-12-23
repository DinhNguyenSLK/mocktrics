# Mocktrics architecture

## Current state

[pyproject.toml](../pyproject.toml) exposes the console command `mocktrics`. Its [entry point](../src/mocktrics/__init__.py) prints a greeting. The [placeholder test](../tests/test_placeholder.py) does not exercise that behavior.

FastAPI, LangChain and LangGraph are declared dependencies. The scaffold has no HTTP application, graph, model provider or persistence contract. Confirm product requirements with the user before selecting these components.

## Placement guide for future work

Start with one focused Python module for a small capability. Split it when responsibilities diverge. The following paths are options relative to `src/mocktrics/`. Create each only when it has a real caller.

| Responsibility | Suggested location | Boundary |
| --- | --- | --- |
| CLI | `cli.py` | Parse arguments, invoke the operation and format output. Preserve the console entry point. |
| HTTP | `api/` | Validate requests, map results to responses and translate expected failures into HTTP errors. |
| Application behavior | `services/` | Implement use cases with ordinary Python inputs and results. Share logic across entry points. |
| Graph orchestration | `workflows/` | Define typed state, transitions, nodes and explicit termination for multi-step work. |
| External I/O | `integrations/` | Adapt model, storage or retrieval clients. Keep provider-specific objects here. |
| Runtime setup | `config.py` and the application entry point | Validate required settings at startup and supply dependencies to callers. |

## Dependency direction

An entry point constructs dependencies and calls a use case. The use case can accept a callable for external work. A workflow can coordinate several such operations. Keep request objects, CLI printing and provider SDK types out of shared logic. Avoid circular imports between services and workflows.

For example, if a CLI operation later needs an HTTP endpoint, extract its calculation into a function first. Call that function from both entry points and test it directly. Introduce a graph only when the operation needs explicit state transitions.

## Verification by boundary

- Test pure functions with representative inputs and edge cases. Keep fixtures under `tests/` and mirror the package structure as the suite grows.
- Exercise CLI output and exit behavior or HTTP status and response shape at the relevant entry point.
- For workflows, simulate success, provider failure and termination. Bound retries and check for duplicated writes when a step repeats.
- Use temporary directories and synthetic documents for ingestion tests. Keep local data and live credentials out of test fixtures.

When a proposed component is implemented, update the current state, link its real entry point and document its verification command.
