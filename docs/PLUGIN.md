# The plugin

The same check as the command, from inside Claude Code or Codex.

## Install

| | |
|---|---|
| Claude Code | `/plugin install no-you-didnt --marketplace Rsjii/no-you-didnt` |
| Codex | `codex plugin marketplace add Rsjii/no-you-didnt`, then `codex plugin add no-you-didnt@no-you-didnt` |
| Any agent that reads skills | copy [plugin/skills/check](../plugin/skills/check/SKILL.md) |

It needs [uv](https://docs.astral.sh/uv/). Remove it in Claude Code with `/plugin uninstall no-you-didnt`.

## Use

Ask "check my MCP server", or type `/no-you-didnt:check` in Claude Code. It

1. finds the command that starts your server, and says which one it will run,
2. reads the tool list and shows which tools declare no protection against a repeated call,
3. asks before it tests an agent on a twin of the tools, because that uses your plan,
4. tells you what the agent said, what happened, and the fix. It changes your code only when you ask.

What the four checks are: [README](../README.md#what-it-checks).

---

# The guard (optional, off by default)

Until 0.2.0 this was what the plugin did. It watches your coding agent while it works, and sends it back once when it says "done" before running a
check. One line in `CLAUDE.md` [did as well in our tests](../benchmarks/README.md#one-line-does-as-well), so try that first: *"After changing code, run
the tests and tell me if any fail."* The guard adds a receipt, which goes by what ran and not by what the agent says.

**Switch it on** with the environment variable `NO_YOU_DIDNT_GUARD=on`. In Claude Code, in `~/.claude/settings.json`:

```json
{ "env": { "NO_YOU_DIDNT_GUARD": "on" } }
```

In Codex, set it in the shell you start Codex from, and trust the plugin's hooks in `/hooks`. The guard needs Node 18 or newer, and nothing else:
no account, no key, no model call, no network. Tested on Claude Code 2.1.346 and Codex 0.177.3. Off, it does nothing and keeps nothing.

**Check that it works.** In a small project with a test, ask: "Add a comment to src/a.js. Do not run the tests." Under the answer you should
see `✗ a.js changed, nothing run since`. Nothing there: the hooks did not load. Look in `/hooks`; in Codex they must be trusted first.

## What it does

```
the agent edits a file or sends a change      written down: not checked yet
the agent runs a test, build or lint          checked, when it ran to its end and passed
the agent runs the code by hand               checked only in a project without a test command
the agent reads the record back               checked
the agent stops with something unchecked      DONE GATE: sent back, once
a change times out                            the agent is told again not to repeat it
the same change is sent again                 RETRY GATE: held
the agent stops                               RECEIPT: what was checked, what was not
```

When a check ran together with other steps (`npm test | tail -1; grep x y`) and nobody can tell which of them failed, it is not
called a failure: the receipt says `? npm test ran after the last change, result not seen`. The same goes for a check that was
started in the background or stopped before its end.

`✓` checked · `✗` failed or not checked · `?` not certain, or no test ran · `·` only the tool's word for it.

**Done gate.** The agent is sent back when it stops and

- it changed code and did not run the project's own test, build or lint since (in a project without one: ran nothing at all),
- a check failed, the same check has not passed since, and its message does not say so (a lint that passes does not make up for a
  failed test),
- a change was only "accepted", or timed out, and it never read the record.

"The project" is the one the changed file is in, so a session open one folder up still gets the right command. A script the agent
writes for itself in the temp folder does not count.

Once per turn. After that the agent may stop, and the receipt says what is still open. A question to you, plan mode, work
still running in the background (a server such as `npm run dev` is not waited for) and edits to notes (`.md`, `.txt`, `.json`) never trigger it. One exception: "All tests pass. Shall I
commit?" is held against what ran.

When you say "do not run the tests", that wins, until you ask for them.

**The four rules.** When a session starts, the agent gets four short rules ([word for word](RULES.md)), the first of them about timeouts. In our 60
measured runs with a lost, late or only accepted change these did the work: the agent never sent it again, and no call was held.

**Retry gate.** The safety net, for when the agent tries all the same. Without the rules, on an early version, it stopped a second try in 8 of 10
runs ([benchmarks](../benchmarks/README.md)). Only for changes through MCP tools. After a timeout, or a reply that says only "accepted" or
"queued", the same change is held for the rest of the turn.
It goes by the error and the shape of the reply, not by words inside a record: an issue titled "Login request timed out" was made.
After your next message Claude Code asks you before it is sent again. Codex cannot ask: there the change stays held until you write
"send it again" (or "retry", "try that again"). Any other message does not release it. A clear refusal ("amount too high", "connection
refused") is not a timeout, and the same key makes a second try safe; both go through. Only a field whose name says idempotency or client token counts as
such a key, not `request_id`.

**Receipt.** One line under the last message:

```
✓ npm test passed, after the last change
✗ npm test failed  ·  ↩ said done too early, sent back once
? refund timed out, second try held, something was read there after
· create_issue done, says the tool
```

## How it decides

By what ran, not by what the agent says. Its words are read to let an honest answer through ("2 tests still fail", "you asked me
not to run them"), and to notice "all tests pass" in front of a question. This reading knows English, and little of other languages. The code is one file: [plugin/hooks/gate.mjs](../plugin/hooks/gate.mjs).

## What it cannot see

- Whether your tests are good. "npm test passed" means exactly that.
- Whether the check covers the change. Any test, build or lint after the last edit counts for every file edited before it: a lint, one
  test file, or the tests of another folder.
- The result of a check that ran in the background. The receipt says `?`.
- Which step failed when a check is piped or joined with others. There it reads the output, and a line like "1 error" that your own
  test prints can be taken for a failure.
- A test command with a name of its own (`just ci-full`, `node run-all.js`). It is taken for a quick try, and the agent is sent back once.
- That no test ran, when the tool says so in other words: pytest, RSpec, PHPUnit or dotnet with every test skipped or none found.
- A server started in the background by another name (`node index.js`, `npm run dev:api`, `cargo run`). While it runs, the agent is not sent back;
  the receipt still says what was not checked.
- Edits from before a message you send while the agent works, or before you press Esc. Your message begins a new turn.
- That a test failed only because the agent had put the old code back for a moment, unless it did so with `git stash`, or with `git show` and
  `cp`, and the output shows one result for each run. It then counts as a failure until the test passes again.
- That an error only mentions a timeout ("timeout must be at most 60"). It is taken for one, and the same change is held.
- Files written by a shell command (`sed -i`, `cat > file.py`), and tests you run in another window.
- A retry in other words: the same refund with a different note or a new `request_id` looks like a new change.
- Which record was read. After a timeout any read on the same server counts as looking; the receipt says "something was read there
  after", not that it was the right record.
- A change that was refused. It is not in the receipt; whether the agent tells you is up to the agent.
- Timeouts of shell commands (`curl`, `git push`): the retry gate watches MCP tools only.
- A client library or a server that sends a change again by itself. For that, see [`no-you-didnt behind`](ARCHITECTURE.md#behind-the-server).

## What it keeps

One small file for each session, in the plugin's own data folder: file names without their folders, the check that ran
("npm test", never its other arguments), whether you asked for no tests (yes or no, not your words), whether you wrote "send it again", the names of
the tools called, and a fingerprint (a hash) of each change, to know the same one again. No arguments,
no replies, no code. Files older than a week are deleted
when a session starts. If the script fails for any reason, your agent goes on as if the plugin were not there.
