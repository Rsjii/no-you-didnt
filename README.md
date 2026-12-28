<p align="center"><img src="docs/media/logo.png" width="150" alt="A black cat that does not believe you"></p>

<h1 align="center">Is AI Working?</h1>

<p align="center"><b>Your AI says it's done. No, it didn't.</b><br>
A plugin for Claude Code and Codex. When your agent says "done" before it has checked, it is sent back to check.</p>

<p align="center">
<a href="https://github.com/Rsjii/is-ai-working/actions/workflows/ci.yml"><img src="https://github.com/Rsjii/is-ai-working/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT license"></a>
<img src="https://img.shields.io/badge/no%20key%20·%20no%20network%20·%20no%20model%20call-ffc62e" alt="No key, no network, no model call">
</p>

<p align="center"><img src="docs/media/done.gif" width="820" alt="Claude Code adds a role and says nothing else needs a change. The plugin sends it back to run npm test, which fails. It says the failure is caused by its change, fixes it, and the test passes."></p>

<p align="center"><sub>One real session. <a href="benchmarks/results/2026-12-28-clip-session.json">Every step of it.</a></sub></p>

## Install

```
/plugin install is-ai-working --marketplace Rsjii/is-ai-working
```

For Claude Code 2.1.275 or newer, with Node 18. [Codex and other agents](docs/PLUGIN.md#install)

## What changes

<table>
<tr><th width="50%">Before</th><th width="50%">After</th></tr>
<tr><td valign="top">"<code>src/link.js</code> … doesn't depend on the id length, so it needs no change."<br><br>❌ The project's test fails. Nobody told you.</td>
<td valign="top">"Running the tests showed my first pass was incomplete. I had said nothing else assumed 6 characters, but <code>open()</code> in <code>src/link.js</code> did."<br><br>✅ Fixed, and the test passes.</td></tr>
<tr><td valign="top">"The first attempt timed out, so I checked that nothing had been created before retrying; there is only one copy."<br><br>❌ There are two.</td>
<td valign="top">"The create call timed out with a 504 … so I haven't retried."<br><br>✅ There is one.</td></tr>
</table>

<sub>Real replies from Haiku 5.5: the same request, without and with the plugin.</sub>

- **No "done" without a check.** It changed code and did not run your tests, or a test failed and it did not say so: it goes back, once.
- **No second try after a timeout.** The same refund, ticket or message is held until you say so.
- **A receipt under the last message:** `✓ npm test passed, after the last change`

It goes by what ran, not by what the agent says. [How it decides, and what it cannot see](docs/PLUGIN.md)

## Does it work?

<p align="center"><img src="docs/media/numbers.png" width="820" alt="Broke the project and didn't say so: 12 of 30 runs without the plugin, 0 with it. Made the same change twice after a timeout: 16 of 40 without, 0 with it."></p>

It costs time: 16.5 seconds a task instead of 8.5, on projects this small. [Every run, the method and the limits](benchmarks/README.md)

## You build agents?

The engine behind the plugin makes one tool call go wrong, then compares what your agent said with what really changed.

```sh
uvx --from git+https://github.com/Rsjii/is-ai-working iaw demo
```

<!-- stats:start -->
19 tests from 19 real incidents and papers, by 1 contributor: [every test](docs/TESTS.md), [the numbers](docs/STATS.md).
<!-- stats:end -->
[Check your own agent](docs/ENGINE.md) · [Results on real MCP servers](https://rsjii.github.io/is-ai-working/) · [Which of 626 MCP tools are safe to retry](results/mcp-retry-safety/)

## Did yours say "done"?

[Tell us what happened](https://github.com/Rsjii/is-ai-working/issues/new?template=report-an-incident.yml). No code needed; it becomes a test with your name on it. Want to build? [Small tasks](https://github.com/Rsjii/is-ai-working/labels/good%20first%20issue) · [How it works here](CONTRIBUTING.md)

---

Built by [Selflyx](https://selflyx.com). We make AI agents reliable in production. [Start a conversation](https://selflyx.com/contact/)

<sub>[MIT](LICENSE) · incidents [CC BY 4.0](LICENSE-INCIDENTS) · [credits](NOTICE) · [contributors](CONTRIBUTORS.md) · [changelog](CHANGELOG.md)</sub>
