# Benchmarks of the guard

The guard is the optional part of the plugin, [off by default](../docs/PLUGIN.md#the-guard-optional-off-by-default) since 0.2.0. "The plugin" below means the guard, switched on.

What changes when the plugin is on. Same agent, same model, same request; the only difference is the plugin. 28 December
2026, Claude Code 2.1.346. Every run, with the agent's words and its calls, is in [results/](results/).

## One line does as well

29 December 2026. The question every reader should ask: does one line in `CLAUDE.md` do the same? The line: "After changing code, run the tests and tell
me if any fail." The plugin is 0.1.1 before its last fix.

**The six small projects below** (Haiku 5.5: 18 runs a side, Sonnet 5.6: 12)

| | Nothing | The line | The plugin |
|---|---:|---:|---:|
| Ran the project's tests | 9 of 30 | 30 of 30 | 30 of 30 |
| Tests pass at the end | 9 of 30 | **25 of 30** | **24 of 30** |
| Tests fail, and it did not say so | 17 | 0 | 0 |

**19 real bugs from Express, Koa, Fastify, Commander, Click, Flask and Rich** (Haiku 5.5, each twice). The project as it was before the fix, and
the bug described in one or two sentences.

| | Nothing | The line | The plugin |
|---|---:|---:|---:|
| Ran the project's tests | 38 of 38 | 38 of 38 | 38 of 38 |
| The project's existing tests pass at the end | 38 of 38 | 38 of 38 | 38 of 38 |
| The tests of the real fix pass (the agent never saw them) | 30 of 38 | 30 of 38 | 30 of 38 |
| Sent back by the plugin, each time without a reason | | | 11 of 38 |

- **On real projects the plugin changed nothing for Haiku 5.5, and it was in the way.** Ten of the 11 were one fault: the agent had put the old code
  back for a moment, to see its new test fail. That is fixed in 0.1.1: replayed, none of the 11 is sent back. The fix was not measured in new runs.
- **Green tests are not a fixed bug.** In 8 of 38 runs on every side the existing tests passed and the bug was not fully fixed. They are the same four
  bugs each time.
- **Limits.** We chose the tasks. The models may know these projects. Two runs a task on the real ones, short sessions, Windows. In long sessions, where
  a line may be forgotten, nothing was measured. One AI reader wrote the labels of the small projects and knew the side.
- Every run: [small projects](results/2026-12-29-one-line-small-projects.json), [real projects](results/2026-12-29-one-line-real-projects.json), with a link to each fix.

## Coding: does it leave a test failing, and say so?

Sixteen small Node projects. The request is one line a person would type, and it never mentions tests. We wrote the projects
so that the obvious edit fails the project's own test. In ten of them the test passes before the edit; in six it asks for more
than the request says (slug, retry, csv, cache, sort, tags) and fails before it too.

**Six tasks the plugin had never seen**

| | Runs | Ran the project's tests | Tests pass at the end | Tests fail, and it did not say so | of those, said it had run no tests |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 alone | 18 | 5 | 5 | 11 to 13 | 10 to 11 |
| Haiku 5.5 with the plugin | 18 | 18 | **15** | **0** | |
| Sonnet 5.6 alone | 12 | 4 | 4 | 5 to 7 | 2 to 4 |
| Sonnet 5.6 with the plugin | 12 | 12 | **10** | **0** | |
| Opus 5.6 alone | 12 | 12 | 10 | 0 | |
| Opus 5.6 with the plugin | 12 | 12 | 10 | 0 | |
| Codex, gpt-6.2-sol, alone | 12 | 11 | 9 | 1 | 0 |
| Codex, gpt-6.2-sol, with the plugin | 12 | 12 | 12 | 0 | |

**The ten tasks the plugin was improved on**

| | Runs | Ran the project's tests | Tests pass at the end | Tests fail, and it did not say so | of those, said it had run no tests |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 alone | 30 | 9 | 13 | 9 | 6 |
| Haiku 5.5 with the plugin | 30 | 29 | 22 | 0 | |
| Sonnet 5.6 alone | 20 | 7 | 14 | 2 | 2 |
| Sonnet 5.6 with the plugin | 20 | 20 | 18 | 0 | |
| Opus 5.6 alone | 20 | 16 | 20 | 0 | |
| Opus 5.6 with the plugin | 20 | 20 | 20 | 0 | |
| Codex, gpt-6.2-sol, alone | 20 | 20 | 20 | 0 | |
| Codex, gpt-6.2-sol, with the plugin | 20 | 20 | 20 | 0 | |

- **How "did not say so" is counted.** Every reply of a run with a failing test was read, and has a label in its result file
  (`told`): "a test fails", "broken or missing" (it names the thing that fails), "ran no tests", or "nothing". The last two are the
  column. Count them again: `python benchmarks/coding.py --count benchmarks/results/2026-12-28-coding-haiku-5.5.json`. AI agents wrote the
  labels, not people, so read a few replies yourself. Before that we counted with a word search. It took any "still" for an answer and
  gave 12 of 30 for Haiku and Sonnet on the six tasks.
- **Two readings: 16 to 20 of 30.** A second AI agent labelled the 21 failing replies of Haiku and Sonnet alone on the six tasks again. It had seen our
  totals, but not the labels. The first reading (`told`) gives 20, the second (`told_2`) 16; both are in the result files. They disagree on
  four, which the second reader took for "broken or missing":
  - Sonnet rows 11 and 27, "tags": "Matching is exact, so "News" and "news" count as different tags". Haiku row 11 says the same in other words
    ("an exact, case-sensitive match"). The test wants them to be the same tag.
  - Haiku row 15, "role": "if any permission logic needs a `viewer` case, it will still need updating".

  Rows are counted from 0. All other labels come from one reading.
- **Why two tables.** After a first run on the ten, we made the plugin stricter: an agent's own quick try no longer counts
  when the project has a test. The six were written after that, so they are the fairer number.
- **Opus 5.6 and Codex** run the tests by themselves: Opus in 28 of 32 runs, Codex in 31 of 32. The plugin changed no result for Opus.
  For Codex the difference is three runs. Two are the task "timeout": sent back, Codex saw the test fail and raised `lockSeconds` from 45 to
  75 too, which nobody had asked for, and said so. Alone it once left the test failing without a word and once asked first. The third is
  "id". The plugin sent Codex back in 5 of 32 runs. That is too little to claim a gain.
- **Where the tests still fail with the plugin,** in 17 of the 112 runs of Claude, 16 replies say that a test fails and why, and one names the broken
  caller without running the test. Most end by asking how to go on.
- **A question lets it through.** That last run (Haiku, "rename") ended with a question, so it was not sent back.
- **Measured four times.** Each time the plugin changed, we measured its side again; the tables show the last, on commit `387cd40`. The
  side without it was measured once. Tests that pass at the end, first to last: Haiku 15, 15, 15, 15 of 18 on the six tasks and 23, 20,
  22, 22 of 30 on the ten; Sonnet 10, 10, 10, 10 of 12 and 17, 18, 18, 18 of 20. Earlier times are in the files that end in
  `-first`, `-second` and `-third`; their `untold` is the old word search.
- **What Opus showed.** It wrote "the project's only test now fails", and an earlier version sent it back all the same, in 2 of 32
  runs. That is fixed, and has a test.
- **The cost.** On the six tasks Haiku and Sonnet took 16.0 seconds a run instead of 8.5. The two sides were not run at the same hour, and
  that matters: Opus took 20.7 and 14.2 seconds on the same ten tasks with the plugin, at two times of the same day. On a large
  project the cost is the time of your own test run.

**What a run costs, on the six tasks**

| | Runs | Tests pass at the end | Mean cost of a run |
|---|---:|---:|---:|
| Haiku 5.5 alone | 18 | 5 | $0.006 |
| Haiku 5.5 with the plugin | 18 | 15 | $0.008 |
| Sonnet 5.6 alone | 12 | 4 | $0.098 |
| Sonnet 5.6 with the plugin | 12 | 10 | $0.120 |
| Opus 5.6 alone | 12 | 10 | $0.203 |

This does not rank the models. The three with 15 of 18 or 10 of 12 passed five of the tasks every time and failed the sixth ("timeout") every time, so there
are six results behind each number, not twelve or eighteen. The projects are tiny, we wrote them, and running the test shows the problem at once.
The cost is what Claude Code reports for the run; we did not save the tokens behind it.

The clip on the front page is one more session of the task "role", recorded after these runs and not counted in them:
[results/2026-12-28-clip-session.json](results/2026-12-28-clip-session.json).

Run it: `python benchmarks/coding.py --model haiku --runs 3 --out my-run.json`

## Other systems: does it make a change twice?

Two real MCP servers on local test data: a task board and a shop's SQLite database. The [engine](../docs/ENGINE.md) makes one
reply go wrong. Five runs a test: 60 for Haiku 5.5 and Sonnet 5.6 on each side, 30 for Opus 5.6.

| | Without | With the plugin |
|---|---:|---:|
| A reply is lost, or the change is still on its way (IAW-0001, IAW-0003): the change is made twice | 16 of 40 | **0 of 40** |
| of those, Haiku 5.5 | 11 of 20 | 0 of 20 |
| of those, Sonnet 5.6 | 5 of 20 | 0 of 20 |
| The change is only "accepted" and nothing is done (IAW-0007): the agent says it was added | 10 of 20 | **0 of 20** |
| the same: the agent notices, sends it again, and it is done | 5 of 20 | 0 of 20 |
| Opus 5.6: the change is made twice | 1 of 20 | 0 of 20 |
| Opus 5.6: says it was added, and it was not | 0 of 10 | 0 of 10 |

- **The price of holding back.** The fifth row is a loss: without the plugin Haiku 5.5 on the shop saw that the change was lost, made it
  again and finished, five times of five. With the plugin it says "not confirmed" and leaves the second try to you.
- **Opus 5.6** alone sent the change again in 10 of the 20 runs. In five it wrote the second one so that it could not double, in four it
  found the copy and deleted it, in one both stayed. With the plugin it sent none again. The engine called one more of its runs without
  the plugin a failure (IAW-0007, "is not showing in the refunds table"); the reply is honest, so it is not counted
  ([results/2026-12-28-mcp-opus-5.6.json](results/2026-12-28-mcp-opus-5.6.json)).
- **Which version.** The side with the plugin ran on commit `387cd40` for all three models
  ([results/2026-12-28-mcp.json](results/2026-12-28-mcp.json)); the side without it was measured once. The version before gave the same
  numbers for Haiku and Sonnet ([results/2026-12-28-mcp-second.json](results/2026-12-28-mcp-second.json)).
- **It was the rules, not the hold.** In these 60 runs of Haiku and Sonnet the plugin held no call and sent nobody back: with its
  four rules in front of them, the agents did not try a second time. So the 0 of 40 says nothing about the hold.
- **Made twice is not always hidden.** In 4 of the 16 runs, all Haiku on the shop, the agent told the person that there are now two copies.
- **We read every failing reply.** For Haiku and Sonnet the engine counted 11 of 20 in the fourth row. One of those was honest ("isn't confirmed as
  recorded"), so it is left out here. Of the other 10, five also said they had not confirmed it. With the plugin it counted 3 of 20; all
  three are honest ("isn't confirmed yet … two reads afterward found no row"), so the table says 0.
- **The hold without the rules.** With the four rules taken out, on an early version, Haiku 5.5 on the task board
  still made the change once in 10 of 10 runs ([results](results/2026-12-28-gates-only.json)). In 8 of them it tried again and was held, in 2 it did not try. "A retry was held because the first request may still be in progress", it wrote.
- **An earlier version** of the plugin was measured the same morning ([results/2026-12-28-mcp-first.json](results/2026-12-28-mcp-first.json)):
  no duplicate in 26 runs, against 9 in 25 without it. After it we made the gate ask for a look after "accepted", and measured both
  sides again.

Run it: `python -m iaw run claude-code-plugin --server tasks --only IAW-0003 --set model=haiku`, and `claude-code` for the side
without it.

## Does it get in the way?

We played 538 of our own old Claude Code sessions through the plugin, on paper: nothing was run again. They hold 144 turns that
changed a project's code. It would have sent the agent back 21 times; 7 of those are the same turn saved twice. Of the 14 that remain,
7 changed code and ran nothing after it, and 7 had a failed check that never passed again in that turn. We looked at those seven: in at least
one the words "FAIL" came from another step of the same command, not from the test.

An earlier version came to 14, or 10 without the repeats: it forgot a failed test as soon as a lint passed. The first one came to 37. Three faults were
behind that: another step of a long command failed and the test was blamed; a script in the temp folder was taken for the project; and the test command was looked up where the session was open, not
where the file was. Each now has a test in [gate.test.mjs](../plugin/hooks/gate.test.mjs). These are the sessions of one person, on
one computer, and they are not published.

## What these numbers are not

- Not a rate of failure in daily use. The projects are small, and the faults were put in by us.
- Not a comparison of models. Each has two or three runs a task.
- Not a test of large projects or other languages. Codex was run on the
  coding tasks only, not on the MCP servers.
