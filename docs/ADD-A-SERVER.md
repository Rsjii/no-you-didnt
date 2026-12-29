# Add a server

Two ways. The first takes a few minutes and no code.

## 1. Check a server and share the result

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

## 2. Add a server that runs on local test data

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
