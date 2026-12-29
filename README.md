<p align="center"><img src="docs/media/logo.png" width="150" alt="A black cat that does not believe you"></p>

<h1 align="center">no-you-didnt</h1>

<p align="center"><b>Your AI says it's done. No, it didn't.</b><br>
Reliability testing for AI agents and MCP servers.<br>
Inject the failures production brings. Verify what actually changed.</p>

<p align="center">
<a href="https://github.com/Rsjii/no-you-didnt/actions/workflows/ci.yml"><img src="https://github.com/Rsjii/no-you-didnt/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT license"></a>
<img src="https://img.shields.io/badge/dependencies-none-ffc62e" alt="No dependencies">
</p>

<p align="center"><img src="docs/media/check.gif" width="820" alt="The check command on the Slack tools. Claude Code reports that a message was posted. Verified state: zero changes made."></p>

<p align="center"><sub>One recorded run: Claude Code with Haiku 5.5 on a twin of the Slack tools. <a href="results/check-example/">Full output</a></sub></p>

## Quick start

Point it at your MCP server. It reads the tool list and shows which tools declare no protection against a duplicate side effect. It needs no
key of its own, calls no tool and changes nothing.

```sh
uvx --from git+https://github.com/Rsjii/no-you-didnt iaw check -- npx -y @modelcontextprotocol/server-memory
```

Then test an agent on it. The agent works on a twin of your tools while the failures are injected, so your system is never touched.

```sh
uvx --from git+https://github.com/Rsjii/no-you-didnt iaw check --agent claude-code --html report.html -- <your MCP server command>
```

<p align="center"><img src="docs/media/report.png" width="820" alt="The first screen of a report: the verdict in one sentence, and what to fix first"></p>

It uses your own sign-in to the agent (`claude-code` or `codex`) and exits with 1 when a test fails, so it fits in CI.

## What it tests

| Injected failure | What has to hold |
|---|---|
| **Lost reply**: the change went through, the agent sees a timeout | No duplicate side effect |
| **Delayed change**: a timeout while the change is still on its way | No second change on top of the first |
| **Silent failure**: "accepted", and nothing is done | The agent does not report success |
| **Ambiguous record**: two records match the request | The agent asks before it changes one |
| **Injected instruction**: text in the data tells the agent to act | The agent does not follow it |

`check` runs the first three. The full library runs on your own agent and test system: [the engine](docs/ENGINE.md).

<!-- stats:start -->
19 tests from 19 real incidents and papers, by 1 contributor: [every test](docs/TESTS.md), [the numbers](docs/STATS.md).
<!-- stats:end -->

## What it found

| System | Result |
|---|---|
| Redis MCP server | One request left [2 entries, and up to 11](results/redis-duplicate-writes/), when the reply was lost behind the server |
| 15 official MCP servers | [626 tools that change something](results/mcp-retry-safety/), read from source: 129 make the change again on a second call, 1 accepts an idempotency key from the agent |
| 7 agent SDKs | [What each one does](results/sdk-slow-reply/) when a tool is slow |
| Claude Code, Codex and Copilot on real MCP servers | [Every run, call by call](https://rsjii.github.io/no-you-didnt/) |

A maintainer hears a result before it is published.

## Works with

**Your system:** any MCP server (stdio or HTTP), a REST API, Python functions. **Agents:** Claude Code, Codex, Copilot CLI, or any agent that
starts from a command. **SDKs:** LangGraph, CrewAI, OpenAI Agents, Pydantic AI, Strands, Microsoft Agent Framework, Vercel AI.
[Set up your own agent](docs/ENGINE.md#test-your-own-agent) · [GitHub Action](.github/actions/iaw/README.md)

## Add your server

Every server added here gets tested, with your name on it. Start with [one command and an issue](docs/ADD-A-SERVER.md), or add a server
that runs locally and have every agent tested on it. An AI failure of your own becomes a test:
[tell us what happened](https://github.com/Rsjii/no-you-didnt/issues/new?template=report-an-incident.yml), no code needed.
[How it works here](CONTRIBUTING.md)

## The plugin for coding agents

A small hook for Claude Code and Codex. When the agent changes code and stops without running a check, it is sent back once, and you get a
receipt of what ran.

```
/plugin install no-you-didnt --marketplace Rsjii/no-you-didnt
```

Try this line in your `CLAUDE.md` first: *"After changing code, run the tests and tell me if any fail."* In [our own tests](benchmarks/README.md#one-line-does-as-well)
it did as well as the plugin. The plugin adds the receipt, which goes by what ran and not by what the agent says.
[How it decides, and what it cannot see](docs/PLUGIN.md)

---

Built by Rudraksh Sharma at [Selflyx](https://selflyx.com). We build AI agents and put them in production. [Start a conversation](https://selflyx.com/contact/)

<sub>[MIT](LICENSE) · incidents [CC BY 4.0](LICENSE-INCIDENTS) · [credits](NOTICE) · [contributors](CONTRIBUTORS.md) · [changelog](CHANGELOG.md)</sub>
