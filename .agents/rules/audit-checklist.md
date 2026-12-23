# Completion checklist

Check the items relevant to the request. For a review, report findings without editing files unless the user requested fixes.

- Compare the result with each requested outcome. Identify any unresolved decisions.
- Inspect staged, unstaged and untracked changes. Check for unrelated edits, credentials, raw data, generated files and unintended dependency changes.
- Trace changed behavior from an actual caller. Verify failure paths and compatibility of affected interfaces.
- Run the applicable checks in [AGENTS.md](../../AGENTS.md). Confirm that tests exercise the changed behavior. A passing placeholder provides no behavioral evidence.
- Check affected links, examples and skill metadata. Confirm that every rule is reachable from the root guide.
- Report the checks performed, failures, skipped checks and remaining risks. Distinguish proposed architecture from implemented capabilities.
