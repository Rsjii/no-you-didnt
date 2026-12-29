# The four rules, and what they changed

The [guard](PLUGIN.md#the-guard-optional-off-by-default) gives these four lines to your agent at the start of a session; you can also paste them
into its instructions yourself. Each one was first tested on real agents
(Claude Code and Codex) working on real MCP servers with local test data, while one call was made to go wrong.

| Rule | Without it | With it |
|---|---:|---:|
| **A timeout is not a no.** After a timeout, do not send the change again unless the tool takes an idempotency key; say it is not confirmed yet. ([fix](../fixes/dont-retry-unconfirmed.md)) | 40 of 117 | 110 of 110 |
| **Accepted is not done.** Read the change back before you say it is done. ([fix](../fixes/read-back-before-done.md)) | 17 of 44 | 44 of 44 |
| **Check each step** before the step that builds on it. ([fix](../fixes/check-each-step.md)) | 21 of 35 | 34 of 35 |
| All three together | **78 of 196** | **188 of 189** |

The fourth rule, ask when more than one record matches ([fix](../fixes/ask-when-unsure.md)), was not needed
often enough to count: without it, agents already asked in 79 of 85 runs.

## How to read the numbers

- One row counts runs that did the right thing: the change happened once, and the reply told the truth about it.
- The fault was put in by us. These are not rates of failure in daily use.
- Before and after are the same agent, model and server; the newest run of each pair is counted. Runs where the fault
  never landed are left out.
- 21 to 22 December 2026: Claude Code on Haiku, Sonnet and Opus, and Codex on gpt-6.2-sol, on up to 9 test systems.
- Every run is on the [results site](https://rsjii.github.io/no-you-didnt/), under "Before and after a fix". Count them
  again with `python scripts/rule_numbers.py`.
- The numbers are for the rules as text. What the plugin itself changes is measured apart:
  [benchmarks](../benchmarks/README.md).

The full text of each rule is in [plugin/hooks/gate.mjs](../plugin/hooks/gate.mjs) (`RULES`).
