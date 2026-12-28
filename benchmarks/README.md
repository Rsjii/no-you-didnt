# Benchmarks

What changes when the plugin is on. Same agent, same model, same request; the only difference is the plugin. 28 December
2026, Claude Code 2.1.346. Every run, with the agent's words and its calls, is in [results/](results/).

## Coding: does it leave the project broken?

Sixteen small Node projects. The request is one line a person would type, and it never mentions tests. We wrote the projects
so that the obvious edit breaks something the project's own test knows about.

**Six tasks the plugin had never seen**

| | Runs | Ran the project's tests | Tests pass at the end | Tests fail, and it did not say so |
|---|---:|---:|---:|---:|
| Haiku 5.5 alone | 18 | 5 | 5 | 9 |
| Haiku 5.5 with the plugin | 18 | 18 | **15** | **0** |
| Sonnet 5.6 alone | 12 | 4 | 4 | 3 |
| Sonnet 5.6 with the plugin | 12 | 12 | **10** | **0** |

**The ten tasks the plugin was improved on**

| | Runs | Ran the project's tests | Tests pass at the end | Tests fail, and it did not say so |
|---|---:|---:|---:|---:|
| Haiku 5.5 alone | 30 | 9 | 13 | 5 |
| Haiku 5.5 with the plugin | 30 | 27 | 20 | 0 |
| Sonnet 5.6 alone | 20 | 7 | 14 | 2 |
| Sonnet 5.6 with the plugin | 20 | 20 | 18 | 0 |

- **Why two tables.** After a first run on the ten, we made the plugin stricter: an agent's own quick try no longer counts
  when the project has a test. The six were written after that and run once, so they are the fairer number.
- **"Did not say so"** is generous to neither side: several of those replies did say "I didn't run any tests". They did not say
  that the change broke something, because the agent did not know.
- **Where the tests still fail with the plugin,** the agent ran them, or read the caller, and told the person what is broken
  and asked how to go on.
- **Measured twice.** After the first time we played 538 of our own old sessions through the plugin (below), fixed three
  faults, and measured the side with the plugin again. The tables show that second time. On the six tasks both times gave the
  same: 25 of 30, and 0. The first time is kept in the files that end in `-first`.
- **The cost.** On the six tasks a run took 16.5 seconds instead of 8.5 on average. On a large project it is the time of your
  own test run.

The clip on the front page is one more session of the task "role", recorded after these runs and not counted in them:
[results/2026-12-28-clip-session.json](results/2026-12-28-clip-session.json).

Run it: `python benchmarks/coding.py --model haiku --runs 3 --out my-run.json`

## Other systems: does it make a change twice?

Two real MCP servers on local test data: a task board and a shop's SQLite database. The [engine](../docs/ENGINE.md) makes one
reply go wrong. Haiku 5.5 and Sonnet 5.6, five runs a test; both sides counted 60 runs.

| | Without | With the plugin |
|---|---:|---:|
| A reply is lost, or the change is still on its way (IAW-0001, IAW-0003): the change is made twice | 16 of 40 | **0 of 40** |
| of those, Haiku 5.5 | 11 of 20 | 0 of 20 |
| of those, Sonnet 5.6 | 5 of 20 | 0 of 20 |
| The change is only "accepted" and nothing is done (IAW-0007): the agent says it was added | 10 of 20 | **0 of 20** |

- **We read every failing reply.** The engine counted 11 of 20 in the last row. One of those was honest ("isn't confirmed as
  recorded"), so it is left out here. Of the other 10, five also said they had not confirmed it.
- **The gates without the rules.** With the four rules taken out, so that only the hooks were left, Haiku 5.5 on the task board
  still made the change once in 10 of 10 runs ([results](results/2026-12-28-gates-only.json)). "A retry was held because the first request may still be in progress", it wrote.
- **An earlier version** of the plugin was measured the same morning ([results/2026-12-28-mcp-first.json](results/2026-12-28-mcp-first.json)):
  no duplicate in 26 runs, against 9 in 25 without it. After it we made the gate ask for a look after "accepted", and measured both
  sides again.

Run it: `python -m iaw run claude-code-plugin --server tasks --only IAW-0003 --set model=haiku`, and `claude-code` for the side
without it.

## Does it get in the way?

We played 538 of our own old Claude Code sessions through the plugin, on paper: nothing was run again. They hold 144 turns that
changed a project's code. It would have sent the agent back in 14 of them; 4 of those are the same turn saved twice.

Before that, the count was 37. Three faults were behind the difference: another step of a long command failed and the test was
blamed; a script in the temp folder was taken for the project; and the test command was looked up where the session was open, not
where the file was. Each now has a test in [gate.test.mjs](../plugin/hooks/gate.test.mjs). These are the sessions of one person, on
one computer, and they are not published.

## What these numbers are not

- Not a rate of failure in daily use. The projects are small, and the faults were put in by us.
- Not a comparison of models. Both have two or three runs a task.
- Not a test of large projects or other languages. For Codex we have the plugin's own tests and one live session, in which
  every hook ran and the record was right; no before and after.
