# Contributing

| You want to | Do this |
|---|---|
| Add an MCP server | [ADD-A-SERVER.md](docs/ADD-A-SERVER.md): one command and an issue, or a server on local test data. The best way to start |
| Claim your server's page | Find it on the [board](https://rsjii.github.io/no-you-didnt/board.html#servers), put its badge in your README, send the [claim form](https://github.com/Rsjii/no-you-didnt/issues/new?template=claim-a-server.yml) |
| Take a small task | [OPEN-TASKS.md](docs/OPEN-TASKS.md): **good first issue** needs no knowledge of the code, **help wanted** needs Python or an agent sign-in. Each names the file, when it is done and how to check it. No need to ask first |
| Say a check was wrong about your agent or server | **Issues → New issue → This test is wrong**, with the output. The most useful report there is |
| Fix the optional guard | One file, `plugin/hooks/gate.mjs`, with a line in `gate.test.mjs` for every new case. `node --test plugin/hooks/gate.test.mjs` |
| Report an AI failure | **Issues → New issue → Report an incident.** No code. We write it up, show it to you, and credit you the way you ask |
| Turn an incident into a test | [GUIDE-ADD.md](GUIDE-ADD.md) |
| Review a test | [GUIDE-REVIEW.md](docs/GUIDE-REVIEW.md) |
| Give an open call its source | An open call (TESTS.md, "Open calls") is a test with no real case yet. Report the case; the test joins the library |
| Change the engine | Read [AGENTS.md](AGENTS.md) and [ARCHITECTURE.md](docs/ARCHITECTURE.md) first; one change per pull request, with a test |

Tick "List me as a contributor" in your pull request and your name goes in the README, CONTRIBUTORS.md and on the board
once it is merged. Ask in an issue to be taken off.

When your pull request is merged, you get a card with your name, a caption and a badge, as a comment on it. If you do
not want it, say so under the pull request or in an issue, and we delete the comment and the picture.

## Rules

- **A source for every claim.** Your own experience counts: mark it `first-hand` and link the issue where you told it.
- **Never invent** a case, a company, a quote or a number.
- **About systems, not people.** No mocking, no private data, no client names without permission, nothing under NDA.
- **Codes never change.** A test keeps its `IAW-` code even when it moves or is rewritten.
- **Results only if anyone can run them again:** model, version, settings, date, runs, the command.

To remove your name or something you added, open an issue and we will take it down.

Everyone here follows the [Code of Conduct](CODE_OF_CONDUCT.md).
