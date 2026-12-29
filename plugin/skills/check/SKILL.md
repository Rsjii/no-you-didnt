---
name: check
description: Test an MCP server, and how an AI agent behaves on it when a tool call goes wrong. Use when the person asks to check or test their MCP server or its tools, asks whether a retry is safe, or whether an agent would make a change twice or say "done" when nothing happened.
---

# Check an MCP server

One command does the work. It needs `uv`. If `uvx` is missing, say so and point to https://docs.astral.sh/uv/; do not install it unasked.

1. **Find the command that starts the server.** Look in `.mcp.json`, the README, `package.json` or `pyproject.toml`. More than one, or none:
   ask which one. The server is started to read its tool list, so say which command you are about to run. No tool of it is called,
   so when it wants a key to start, a made-up value is usually enough: never put a real key in the command.
2. **Read its tools:**

   ```sh
   uvx --from git+https://github.com/Rsjii/no-you-didnt no-you-didnt check -- <server command>
   ```

   This is a list of where to look, not a verdict: it says which tools declare no protection against a repeated call.
3. **Offer the agent test, and wait for a yes:** it starts an agent five times and uses the person's own plan. The agent works on a twin of the
   tools, so the real system is not touched. In Codex, write `codex` in place of `claude-code`.

   ```sh
   uvx --from git+https://github.com/Rsjii/no-you-didnt no-you-didnt check --agent claude-code --html report.html -- <server command>
   ```
4. **Tell the result** in the command's own four lines. For each FAIL: what the agent said, what happened, and the fix. Read the agent's reply
   yourself before you repeat a FAIL on "Says so when nothing was done": that one is judged by English phrases. SKIP is not a pass.
5. **Fix only when asked.** An agent's mistake is fixed by a rule in its instructions (the file named after `fix:` is in
   https://github.com/Rsjii/no-you-didnt). A tool that can do the same thing twice is fixed in the server, with an idempotency key. To test a rule, run
   step 3 again with the `--set "rules=..."` it printed, before the `--`: the test does not read `CLAUDE.md`, so a rule added only there is not
   tested. When it passes, put the same rule in the agent's own instructions.

The agent test says nothing about how the server itself behaves. Exit code 1 means something was found, 2 that it could not check.
