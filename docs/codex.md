# Working with Codex in Mocktrics

Start a new Codex thread at the repository root to pick up the [project instructions](../AGENTS.md) and repository skills. Describe the desired outcome, an example, constraints and how you will recognize success. Ask for a plan only if you want to review the design before edits.

## Choose a workflow

Use a skill name explicitly or describe the matching task. These examples are illustrative requests.

| Task | Example prompt |
| --- | --- |
| [Feature](../.agents/skills/mocktrics-feature/SKILL.md) | `$mocktrics-feature Add a --version flag to the CLI. Preserve the default greeting and test both cases.` |
| [Bug fix](../.agents/skills/mocktrics-fix/SKILL.md) | `$mocktrics-fix The CLI exits with an error when called without arguments. Reproduce it and restore the greeting.` |
| [Refactor](../.agents/skills/mocktrics-refactor/SKILL.md) | `$mocktrics-refactor Extract CLI formatting while preserving output and the public entry point.` |
| [Review](../.agents/skills/mocktrics-review/SKILL.md) | `$mocktrics-review Review all local changes for regressions and missing tests. Leave files unchanged.` |

## Check the setup

In a fresh thread, ask Codex to summarize the project language rules, list the Mocktrics skills and identify the current entry point without editing files. Expect four skills and `mocktrics:main`. If a skill is missing, check the workspace root, its directory name and its SKILL.md frontmatter.

Keep shared rules and the [rule index](../AGENTS.md#task-specific-rules) in AGENTS.md, scope-specific guidance in `.agents/rules/`, file placement decisions in [architecture.md](architecture.md) and specialized procedures in the relevant skill. Keep the name in each skill's metadata aligned with its directory and the invocation in `agents/openai.yaml`.

See OpenAI's guides to [AGENTS.md](https://developers.openai.com/codex/guides/agents-md/) and [skills](https://developers.openai.com/codex/skills/).
