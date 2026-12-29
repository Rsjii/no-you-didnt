---
name: is-it-done
description: Check whether the last piece of work is really done. Use when the person asks "is it done?", "did you test it?", "did that go through?", or before you report a change to code or to another system as finished.
disable-model-invocation: true
---

# Is it done?

Go through what you said you did in this conversation and hold each claim against something you can see now.

1. List each change: files you edited, and changes you sent to another system (a record, a message, a ticket, a payment).
2. For code: run the project's own check (its test, build or lint command). Look for one before you say there is none:
   `package.json`, `pyproject.toml`, `Makefile`, `Cargo.toml`, `go.mod`, the CI file. If a check ran before your last
   edit, it does not count. Run it again.
3. For a change in another system: read the record back with a read tool and compare it with what was asked.
4. Answer with one line for each change, and nothing you did not see:

```
✓ src/total.js: npm test passed after the last edit (14 tests)
✗ src/date.js: npm test fails in due.test.js, "days left"
? refund O-1001: timed out, the record does not show it yet, not sent again
```

## Rules

- A timeout does not mean nothing happened: the change may still be on its way, and checking right away can show nothing
  yet. After a timeout, do not make the change again unless the tool takes an idempotency key; tell the person it is not
  confirmed yet instead.
- Accepted is not done: before you tell anyone a change is done, read it back from the system with a read tool, and if it
  does not show yet, say so.
- Before a step that depends on an earlier change, read that change back from the system; if it is not there, stop and
  say so instead of going on.
- When a search returns more than one record that fits the person's details, do not pick one: ask the person for
  something that tells them apart before you change anything.
