# Python code quality

- Give each function one purpose. Use verbs for actions and domain names for values. Keep validation close to the input and return early on invalid cases.
- Separate calculations from I/O. Pass dependencies explicitly when a function needs a clock, model or external client.
- Type public inputs and results. Use existing structures when they describe the data clearly. Extract a class or shared helper only for a concrete responsibility.
- Keep deployment settings in configuration and domain limits in the relevant policy. Ask the user about unspecified limits.
- Catch specific exceptions where recovery or translation is possible. Preserve the original cause when translating errors. Never silently turn a failure into a successful empty result.
- Keep refactors behavior-preserving. Test the affected public contract before changing internals.
