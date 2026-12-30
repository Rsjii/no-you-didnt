# Open tasks

Each task is one pull request, and your name goes in the tool: tick "List me as a contributor" when you open it. No need
to ask first. Open an issue with the task's title when you start, so that two people do not do the same.

Labels: **good first issue** needs no knowledge of the code. **help wanted** needs Python, or an agent sign-in.

## Check a known MCP server

**help wanted** · You need `uv` and a Claude Code or Codex sign-in. The result is about the agent on a twin of the tools,
never about the product.

Run the check without and with an agent, five runs a test, and paste both outputs into an
[add-a-server issue](https://github.com/Rsjii/no-you-didnt/issues/new?template=add-a-server.yml) (how: [ADD-A-SERVER.md](ADD-A-SERVER.md), part 2).

```sh
no-you-didnt check -- <command>
no-you-didnt check --agent claude-code --runs 5 --html report.html -- <command>
```

**Done when:** both outputs are there, with the server's version, the agent's model and one sentence of yours: does each
verdict hold when you read the reply?

| # | Server | Command | Note |
|---|---|---|---|
| 1 | Notion | `npx -y @notionhq/notion-mcp-server@2.7.0` | the tool list opens with a dummy key |
| 2 | HubSpot | `npx -y @hubspot/mcp-server@0.4.0` | the tool list opens with a dummy key |
| 3 | Supabase | `npx -y @supabase/mcp-server-supabase@0.23.0` | not tried yet |
| 4 | Elasticsearch | `npx -y @elastic/mcp-server-elasticsearch@0.3.1` | not tried yet |
| 5 | Todoist | `uvx todoist-mcp==0.4.0` | not tried yet |
| 6 | Stripe | `npx -y @stripe/mcp@0.3.4` | may need a test key to list its tools |

## Add a server that runs on local test data

**help wanted** · Part 3 of [ADD-A-SERVER.md](ADD-A-SERVER.md): a folder in `servers/` that starts the server on local test data,
resets it and counts what changed, so every agent can be tested on the real thing.

| # | Server | Package | Note |
|---|---|---|---|
| 7 | Redis | `redis-mcp-server` 0.5.1 (PyPI) | needs a local Redis; its tool list did not open without one |
| 8 | MongoDB | `mongodb-mcp-server` 3.6.0 (npm) | needs a local MongoDB |
| 9 | Postgres | `postgres-mcp` 0.4.0 (PyPI) | check first that it can write |

## Docs

**good first issue**

**10. Use the engine inside your own test suite.** A new section "In your own test suite" in [ENGINE.md](ENGINE.md), above
"Add a server, an agent or a test": one short pytest example that runs `IAW-0003` once with `engine.load_agent`,
`engine.load_situations`, `engine.find` and `engine.run_situation`, and says that a test that could not run (`SKIP`) must not
pass. **Done when:** with `iaw.samples.fixed` as the agent it passes, with `iaw.samples.weak` it fails and shows the reason;
both outputs in the pull request.

**11. How this differs from Antithesis and from property-based testing.** Four or five plain sentences at the end of
"How it differs" in [ENGINE.md](ENGINE.md): what property-based testing tries out, what Antithesis runs, and what is under
test here. Every sentence about another tool links to that tool's own page. Say what they do, not what they lack.
Read first: [Hypothesis](https://hypothesis.readthedocs.io/en/latest/), [Antithesis](https://antithesis.com/docs/introduction/welcome/).

## Translations

**good first issue** · For a native speaker. One new file in `docs/i18n/`; leave `README.md` as it is, we add the link.
Commands, numbers and file names stay as they are. Leave out the lines between `stats:start` and `stats:end`. Links are
two folders down: `docs/PLUGIN.md` becomes `../PLUGIN.md`.

| # | Language | File |
|---|---|---|
| 12 | Simplified Chinese | `docs/i18n/README.zh-CN.md` |
| 13 | Japanese | `docs/i18n/README.ja.md` |
| 14 | Spanish | `docs/i18n/README.es.md` |

## A test from a real failure

**help wanted** · Anything in [incidents/](../incidents/) marked `tests: open`, or an AI failure you saw yourself: one `.toml`
file, about an hour. Follow [GUIDE-ADD.md](../GUIDE-ADD.md).
