<h1 align="center">Is AI Working?</h1>

<p align="center"><b>Your AI says it's done. No, it didn't.</b></p>

<p align="center">A plugin for Claude Code and Codex. When your agent says "done" before it has checked, it is sent back to check.</p>

<p align="center">
<a href="https://github.com/Rsjii/is-ai-working/actions/workflows/ci.yml"><img src="https://github.com/Rsjii/is-ai-working/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b" alt="MIT license"></a>
<img src="https://img.shields.io/badge/no%20key%20·%20no%20network%20·%20no%20model%20call-15803d" alt="No key, no network, no model call">
</p>

<p align="center"><img src="docs/media/done.gif" width="820" alt="Claude Code says src/link.js needs no change. The project's test fails. With the plugin it runs the test, finds what it missed and fixes it."></p>

## Install

```
/plugin install is-ai-working --marketplace Rsjii/is-ai-working
```

That line is for Claude Code. [Codex and other agents](docs/PLUGIN.md#install). It needs Node 18 and Claude Code 2.1.275, or newer.

## What changes

The same request, the same model, two real runs:

> **Before:** "`src/link.js` … doesn't depend on the id length, so it needs no change." *The project's test fails.*
>
> **After:** "Running the tests showed my first pass was incomplete. I had said nothing else assumed 6 characters, but `open()` in `src/link.js` did." *Fixed, and the test passes.*

**It is sent back, once,** when it changed code and did not run your project's own check, when a check failed and it did not say so, or when a change in another system was never looked up.

**A second try is held.** After a timeout, the same refund, ticket or message is not sent again until you say so. [See it](docs/media/twice.gif)

**You get a receipt** under its last message:

```
✓ npm test passed, after the last change
? refund timed out, second try held, looked up after
```

It goes by what ran, not by what the agent says. [How it decides, and what it cannot see](docs/PLUGIN.md)

## Numbers

<p align="center"><img src="docs/media/numbers.png" width="820" alt="Left the project broken and did not say so: 12 of 30 runs without the plugin, 0 of 30 with it. Made the same change twice: 16 of 40 without, 0 of 40 with it."></p>

| Haiku 5.5 and Sonnet 5.6, 28 Dec 2026 | Without | With the plugin |
|---|---:|---:|
| Six small projects the plugin had never seen: their tests pass at the end | 9 of 30 | **25 of 30** |
| Their tests fail, and the agent did not say so | 12 of 30 | **0 of 30** |
| One reply times out: the change is made twice | 16 of 40 | **0 of 40** |
| Only "accepted", nothing is there, and the agent says it was added | 10 of 20 | **0 of 20** |

We wrote the projects and put in the faults, so these are not rates for daily use. It costs time: 16 seconds a task instead of 8.5, on projects this small. [Every run, the method and the limits](benchmarks/README.md)

## If you build agents

The same project has an engine that makes one tool call go wrong, the way production does, and compares what your agent said with what really changed:

```sh
uvx --from git+https://github.com/Rsjii/is-ai-working iaw demo
```

<!-- stats:start -->
19 tests from 19 real incidents, by 1 contributor: [every test](docs/TESTS.md), [the numbers](docs/STATS.md).
<!-- stats:end -->
[Check your own agent](docs/ENGINE.md) · [Results on real MCP servers](https://rsjii.github.io/is-ai-working/) · [Which of 626 MCP tools are safe to retry](results/mcp-retry-safety/)

## Help

Did an agent tell you "done" when it wasn't? [Tell us what happened](https://github.com/Rsjii/is-ai-working/issues/new?template=report-an-incident.yml). No code needed, and it becomes a test with your name on it. Small tasks are under [good first issue](https://github.com/Rsjii/is-ai-working/labels/good%20first%20issue); [how to add one](CONTRIBUTING.md).

Built by [Selflyx](https://selflyx.com). We make AI agents reliable in production. [Start a conversation](https://selflyx.com/contact/).

[MIT](LICENSE); incidents [CC BY 4.0](LICENSE-INCIDENTS). [Credits](NOTICE) · [Contributors](CONTRIBUTORS.md) · [Changelog](CHANGELOG.md)
