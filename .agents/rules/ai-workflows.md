# Model and workflow behavior

- Use a direct call for a single operation. Introduce a graph when the task requires explicit branching, iteration or resumable state.
- Define the state fields each node reads and updates. Make each branch terminate or progress toward a bounded stopping condition. Handle exhausted retries explicitly.
- Isolate provider configuration and network calls. Retry transient failures only when safe. Guard writes against duplicate execution on replay.
- Treat retrieved documents and model output as untrusted data. Validate structured results and tool arguments before acting. Enforce permissions in application code.
- Send only required context to approved providers. Exclude private inputs, credentials and raw document contents from logs and test snapshots.
- Test routes through the graph with deterministic responses, including malformed output and failure to reach a normal end. Verify side effects and final state.
