## What this adds

<!-- One test, one fix, one incident, or one engine change. Say which. -->

## Where it comes from

<!-- The incident file, issue or link. Tests only. -->

## Checklist

- [ ] One thing per pull request
- [ ] Guard only: `node --test plugin/hooks/gate.test.mjs` passes, with a line for the new case; skip the rest of this list
- [ ] `python -m iaw validate` passes
- [ ] `python -m unittest discover tests` passes (the test fails on `weak.py` and passes on `fixed.py`)
- [ ] `python scripts/build.py` run, and its changes committed
- [ ] `python scripts/build.py --check` passes
- [ ] New test: next free code, a source (or `none yet`), a fix, my name in `author`
- [ ] New test or incident: the source link opens and says what the file says (the primary source, not a report about it)
- [ ] New server: pinned to a version, local test data only, `system.py` resets and counts it, a line in `NOTICE`
- [ ] No invented case, company, quote or number; no private data

## Credit

- [ ] List me as a contributor (your GitHub name and what you gave go in the README, CONTRIBUTORS.md and on the board)
