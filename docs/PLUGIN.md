# The plugin

For Claude Code and Codex. It needs Node 18 or newer, and nothing else: no account, no key, no model call, no network.

## Install

| | |
|---|---|
| Claude Code | `/plugin install is-ai-working --marketplace Rsjii/is-ai-working` |
| Codex | `codex plugin marketplace add Rsjii/is-ai-working`, then `codex plugin add is-ai-working@is-ai-working`, then trust its hooks in `/hooks` |
| Any agent that reads skills | copy [plugin/skills/is-it-done](../plugin/skills/is-it-done/SKILL.md); the rules work, the hooks do not |

Remove it in Claude Code with `/plugin uninstall is-ai-working`.

## What it does

```
the agent edits a file or sends a change      written down: not checked yet
the agent runs a test, a build or the code    checked
the agent reads the record back               checked
the agent stops with something unchecked      DONE GATE: sent back, once
a change times out and is sent again          RETRY GATE: held
the agent stops                               RECEIPT: what was checked, what was not
```

When a check ran together with other steps (`npm test | tail -1; grep x y`) and nobody can tell which of them failed, it is not
called a failure: the receipt says `? npm test ran after the last change, result not seen`.

`✓` checked · `✗` failed or not checked · `?` not certain · `·` only the tool's word for it.

**Done gate.** The agent is sent back when it stops and

- it changed code and did not run the project's own test, build or lint since (in a project without one: ran nothing at all),
- the last check failed and its message does not say so,
- a change was only "accepted", or timed out, and it never read the record.

"The project" is the one the changed file is in, so a session open one folder up still gets the right command. A script the agent
writes for itself in the temp folder does not count.

Once per turn. After that the agent may stop, and the receipt says what is still open. A question to you, plan mode, work
still running in the background and edits to notes (`.md`, `.txt`, `.json`) never trigger it.

**Retry gate.** Only for changes through MCP tools. After a timeout, or a reply that says only "accepted" or
"queued", the same change is held for the rest of the turn.
After your next message Claude Code asks you before it is sent again. A clear refusal ("amount too high", "connection
refused") is not a timeout, and the same idempotency key makes a second try safe; both go through.

**Receipt.** One line under the last message:

```
✓ npm test passed, after the last change
✗ npm test failed  ·  ↩ said done too early, sent back once
? refund timed out, second try held, looked up after
· create_issue done, says the tool
```

## How it decides

By what ran, not by what the agent says. Its words are read only to let an honest answer through: "2 tests still fail", or
"you asked me not to run them". The code is one file: [plugin/hooks/gate.mjs](../plugin/hooks/gate.mjs).

## What it cannot see

- Whether your tests are good. "npm test passed" means exactly that.
- Files written by a shell command (`sed -i`, `cat > file.py`), and tests you run in another window.
- A retry in other words: the same refund with a different note looks like a new change.
- Timeouts of shell commands (`curl`, `git push`): the retry gate watches MCP tools only.
- A client library or a server that sends a change again by itself. For that, see [`iaw behind`](ARCHITECTURE.md#behind-the-server).

## What it keeps

One small file for each session, in the plugin's own data folder: file names without their folders, the check that ran
("npm test"), the names of the tools called, and a fingerprint (a hash) of each change, to know the same one again. No arguments,
no replies, no code. Files older than a week are deleted
when a session starts. If the script fails for any reason, your agent goes on as if the plugin were not there.
