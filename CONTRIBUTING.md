# Contributing

| You want to | Do this |
|---|---|
| Add an MCP server | [ADD-A-SERVER.md](docs/ADD-A-SERVER.md): one command and an issue, or a server on local test data. The best way to start |
| Take a small task | [good first issue](https://github.com/Rsjii/no-you-didnt/labels/good%20first%20issue): each names the file, when it is done and the command that checks it. No need to ask first |
| Say the plugin was wrong: it held good work, or let a false "done" pass | **Issues → New issue → The plugin was wrong.** The most useful report there is |
| Change the plugin | One file, `plugin/hooks/gate.mjs`, with a line in `gate.test.mjs` for every new case. `node --test plugin/hooks/gate.test.mjs` |
| Report an AI failure | **Issues → New issue → Report an incident.** No code. We write it up, show it to you, and credit you the way you ask |
| Turn an incident into a test | [GUIDE-ADD.md](GUIDE-ADD.md) |
| Review a test | [GUIDE-REVIEW.md](docs/GUIDE-REVIEW.md) |
| Say a test is wrong | **Issues → New issue → This test is wrong** |
| Give an open call its source | An open call (TESTS.md, "Open calls") is a test with no real case yet. Report the case; the test joins the library |
| Change the engine | Read [AGENTS.md](AGENTS.md) and [ARCHITECTURE.md](docs/ARCHITECTURE.md) first; one change per pull request, with a test |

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
