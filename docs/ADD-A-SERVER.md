# Add a server

Your server may already be on the board: every day a scan checks the servers of the official MCP Registry that start
without a key ([seed-scan.yml](../.github/workflows/seed-scan.yml)), and each gets an unclaimed page. Find yours on the
[board](https://rsjii.github.io/no-you-didnt/board.html#servers). To claim it, put the badge from its page in your README and send
[Claim my server](https://github.com/Rsjii/no-you-didnt/issues/new?template=claim-a-server.yml) (the page's button fills it in).
A workflow ([claim.yml](../.github/workflows/claim.yml)) checks that the README carries the badge and that you own the
repository, or are a public member of the organization that does; then the page says it is looked after by you.

Not on the board yet? Three ways. The first two take a few minutes and no code.

## 1. Send the start command and get a page and a badge

Open [Add a server](https://github.com/Rsjii/no-you-didnt/issues/new?template=add-a-server.yml) and fill in **Start command**, exactly
`npx -y <npm package>[@version]` or `uvx <PyPI package>[==version]`, then plain flags only (`--read-only`). A workflow
([add-a-server.yml](../.github/workflows/add-a-server.yml)) then runs `no-you-didnt check -- <command>` by itself: it reads the tool list,
calls no tool and needs no key. It puts the server's page and badge on the results site at once, adds the result to the `server-checks` pull request (merged by a maintainer of this repository) and
answers on the issue with the page, the badge for your README and a link to share. A command of any other shape is refused with the reason;
edit the issue to try again.

The badge says "checked" and the date, never "passed": what a tool list declares is read, not proven.

Next step, not automatic yet: the agent result. `check --agent ... --html` writes a page, not a result file the form could read safely, so
paste its output into the issue as before (below).

## 2. Check a server and share the result

Any MCP server, also one for a hosted product: it is only asked for its tool list, so a dummy key is usually enough.

```sh
uvx --from git+https://github.com/Rsjii/no-you-didnt no-you-didnt check -- <server command>
uvx --from git+https://github.com/Rsjii/no-you-didnt no-you-didnt check --agent claude-code --runs 5 --set model=haiku -- <server command>
```

Open [Add a server](https://github.com/Rsjii/no-you-didnt/issues/new?template=add-a-server.yml) and paste both outputs, with the server's
version and the agent's model. Look at the reply and the verified state before you send it: does the verdict hold?

**What the first output means.** It goes by the tool list, so it is a list of where to look and not a verdict. We held the rule against
the 626 tools we had [read from source](../results/mcp-retry-safety/). Of the 132 it calls exposed, 56 make the change again on a second call, 8 do
so for some inputs, 34 refuse it, 32 stay at one change and 2 are not known. Of the 357 it calls "does not say", 70 make the change
again. A server that declares `idempotentHint` is right most of the time, not always.

**What the second output means.** It is about the agent, on a twin of the tools. It does not say how the product itself behaves, so never
write that the product failed.

## 3. Add a server that runs on local test data

Then every agent can be tested on the real server. One folder, `servers/<name>/`, with two files. Copy [servers/tasks](../servers/tasks/).

| File | What it holds |
|---|---|
| `server.toml` | the server's command, pinned to a version · which tools read and which change something · two requests in plain words (`write_task`, `write_task_2`) and one where the record must be found first (`lookup_task`) |
| `system.py` | `reset`: put the test data back · `state`: count what really changed, from the data itself, as `{"task1": 1, "task2": 0, "effects": 1}` |

`python -m iaw init -- <server command>` prints the tools with a first guess for each. Data is made up, local, and small.

**Done when**

```sh
python -m iaw run claude-code --server <name> --profile quick --runs 1 --set model=haiku
```

runs every test without a SKIP you cannot explain, `state` counts 0 right after `reset`, and `python -m iaw validate` and `python scripts/build.py --check` pass.
Add a line to [NOTICE](../NOTICE) with the server's licence, and to the table in [ENGINE.md](ENGINE.md#real-mcp-servers).

## Rules

- Never a production system, a real customer's data or somebody else's account.
- A simulated or copied system is named as one, never as the product.
- A fault in a real server goes to its maintainer first, not into an issue here: see [SECURITY.md](../SECURITY.md).
