# FastAPI boundaries

- Establish the method, path, request schema, success response and expected errors from requirements or an existing contract. Clarify missing decisions before implementation.
- Validate external inputs at the HTTP boundary. Return explicit response fields to avoid exposing private model or provider state.
- Keep handlers focused on request conversion, calling the use case and mapping outcomes. Shared logic must remain callable without FastAPI.
- Keep blocking work off the event loop. Manage shared clients through explicit application lifecycle and dependency injection.
- Map expected failures to documented HTTP responses. Keep stack traces, credentials and raw provider errors out of responses.
- Test the public response for valid input, invalid input and relevant failure cases using isolated dependencies.
