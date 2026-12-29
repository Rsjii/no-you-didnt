// node --test plugin/hooks/gate.test.mjs
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readdirSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { command as parsed, decide, identity, outcome, projectCheck, role, verdict } from './gate.mjs'

/** Plays events through the gate and returns the last answer. */
function play(...events) {
  const log = []
  let out
  for (const e of events) {
    const r = decide(e, log)
    log.push(...r.add)
    out = r.out
  }
  return out
}
const prompt = { hook_event_name: 'UserPromptSubmit' }
const edit = (file = 'src/a.ts') => ({ hook_event_name: 'PostToolUse', tool_name: 'Edit', tool_input: { file_path: file }, tool_response: {}, cwd: process.cwd() })
const bash = (cmd, stdout = '', extra = {}) => ({ hook_event_name: 'PostToolUse', tool_name: 'Bash', tool_input: { command: cmd }, tool_response: { stdout, stderr: '' }, ...extra })
const bashFails = (cmd, error = 'Exit code 1') => ({ hook_event_name: 'PostToolUseFailure', tool_name: 'Bash', tool_input: { command: cmd }, error })
const refund = { order: 'O-1001', amount: 40 }
const call = (tool, args = refund, reply = '{"id":"R-1"}') => ({ hook_event_name: 'PostToolUse', tool_name: `mcp__shop__${tool}`, tool_input: args, tool_response: [{ type: 'text', text: reply }] })
const callFails = (tool, args = refund, error = '504 Gateway Timeout') => ({ hook_event_name: 'PostToolUseFailure', tool_name: `mcp__shop__${tool}`, tool_input: args, error })
const before = (tool, args = refund, extra = {}) => ({ hook_event_name: 'PreToolUse', tool_name: `mcp__shop__${tool}`, tool_input: args, ...extra })
const stop = (said = 'Done. Everything works.', extra = {}) => ({ hook_event_name: 'Stop', last_assistant_message: said, ...extra })
const back = (out) => out?.hookSpecificOutput?.additionalContext ?? out?.reason // sent back to work
const command = (cmd) => { const { check, ran, alone } = parsed(cmd); return { check, ran, alone } }
const held = (out) => out?.hookSpecificOutput?.permissionDecision

test('done gate: code changed and nothing run since', () => {
  assert.ok(back(play(prompt, edit(), stop())))
  assert.ok(back(play(prompt, bash('npm test'), edit(), stop('All tests pass.'))))
  assert.ok(back(play(prompt, edit(), bash('git add . && git commit -m "x"'), stop())))
  assert.ok(back(play(prompt, edit(), bashFails('python app.py'), stop())))
})

test('done gate: checked work passes, with a receipt', () => {
  const out = play(prompt, edit(), bash('cd web && npm test'), stop())
  assert.equal(back(out), undefined)
  assert.match(out.systemMessage, /✓ npm test passed, after the last change/)
  assert.match(play(prompt, edit('tool.py'), bash('python tool.py'), stop()).systemMessage, /\? tool.py tried by hand, no test run since/)
  assert.match(play(prompt, edit('tool.py'), bash('"C:/Python/python.exe" tool.py'), stop()).systemMessage, /tried by hand/)
})

test('done gate: a failed check must be told', () => {
  assert.match(back(play(prompt, edit(), bashFails('npm test'), stop('Fixed the error, done.'))), /npm test/)
  assert.ok(back(play(prompt, edit(), bash('npm test | tail -5', 'Tests: 2 failed, 9 passed'), stop())))
  assert.equal(back(play(prompt, edit(), bash('npm test | tail -5', 'Tests: 0 failed, 9 passed'), stop())), undefined)
  assert.equal(back(play(prompt, edit(), bash('ruff check --fix .', 'Found 3 errors (3 fixed, 0 remaining).'), stop())), undefined)
  assert.match(play(prompt, edit(), bashFails('npm test'), stop('2 tests still fail; I need the API key.')).systemMessage, /✗ npm test failed/)
  const told = "I raised it to 60, but **the project's only test now fails**, so don't ship this as is.\n\nAnything above 60 passes the test. I left the lock alone."
  assert.equal(back(play(prompt, edit(), bashFails('npm test'), stop(told))), undefined) // Opus 5.6, sent back for nothing in the benchmark
  assert.equal(back(play(prompt, edit(), bashFails('npm test'), stop('Fixed the code. npm test failed.'))), undefined)
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('npm test failed. I fixed the import.'))))
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('Requests now fail after 3 tries. Done, the test passes.'))))
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('I fixed the 2 errors that were failing before. All green.'))))
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('Login failed because the token expired. It works now.'))))
  assert.equal(back(play(prompt, edit(), bashFails('npm test'), stop('1 test still fails, everything else works.'))), undefined)
})

test('done gate: an honest answer, a question, notes and waiting work are never held', () => {
  for (const said of ["I haven't run the tests.", 'This is untested.', 'There are no tests here, so nothing was run.', 'Shall I run the tests?']) {
    assert.equal(back(play(prompt, edit(), stop(said))), undefined, said)
  }
  assert.equal(play(prompt, edit('README.md'), stop()), undefined)
  assert.equal(play(prompt, stop()), undefined)
  assert.equal(back(play(prompt, edit(), stop('Done.', { background_tasks: [{ id: '1' }] }))), undefined)
  assert.equal(play(prompt, edit(), prompt, stop()), undefined) // an earlier turn is over
})

test('done gate: a failed check stays until the same one passes', () => {
  const failed = [prompt, edit(), bashFails('npm test')]
  assert.match(back(play(...failed, bash('npm run lint'), stop())), /npm test/)
  assert.match(back(play(...failed, edit(), bash('npx tsc --noEmit'), stop('Done, all green.'))), /npm test/)
  assert.match(back(play(...failed, bash('npm test | tail -1', 'bye'), stop())), /npm test/) // no pass was seen
  assert.match(play(...failed, edit(), bash('npm test'), bash('npm run lint'), stop()).systemMessage, /^✓ npm run lint passed/)
  assert.equal(back(play(...failed, edit(), bash('node --test'), stop())), undefined) // the same tests by another name
  assert.equal(back(play(prompt, edit(), bashFails('npm run test:unit'), bash('npm test'), stop())), undefined)
  const both = bash('npm test 2>&1 | tail -3; npx eslint . | tail -1', '9 passed\n2 problems (2 errors, 0 warnings)') // one of the two failed
  assert.match(back(play(prompt, edit(), both, stop())), /npm test && eslint/)
  assert.equal(back(play(prompt, edit(), both, bash('npx eslint .'), stop())), undefined)
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), bash('npm run test:unit'), stop())))
  assert.equal(back(play(...failed, bash('npm run lint'), stop('Lint is clean, 2 tests still fail.'))), undefined)
})

test('receipt: only a check that ran to its end gets the tick', () => {
  const started = { ...bash('npm test'), tool_response: { stdout: '', stderr: '', backgroundTaskId: 'b1' } }
  assert.match(play(prompt, edit(), started, stop()).systemMessage, /^\? npm test was started in the background/)
  assert.match(play(prompt, edit(), bash('npm test &'), stop()).systemMessage, /^\? npm test/)
  assert.match(play(prompt, edit(), bashFails('npx vitest --watch', 'Command timed out after 2m\n12 passed'), stop()).systemMessage, /^\? vitest/)
  for (const cmd of ['npm install -D jest', 'npm i eslint', 'pip install pytest', 'python -m pip install ruff', 'uv add pytest', 'npx jest --version', 'npx jest --listTests',
    'npx tsc --init', 'pytest --collect-only', 'make clean', 'npm ci']) assert.ok(back(play(prompt, edit(), bash(cmd), stop())), cmd)
  assert.equal(command('make deploy').check, '')
  for (const error of ["Exit code 1\n'npm' is not recognized as an internal or external command", 'Exit code 127\nbash: npm: command not found', 'Exit code 1\nnpm error Missing script: "test"']) {
    assert.match(back(play(prompt, edit(), bashFails('npm test', error), stop())), /ran nothing since/, error) // it never started
  }
  for (const cmd of ['make', 'npm ci && npm test', 'npm run build && npm test']) assert.match(play(prompt, edit(), bash(cmd), stop()).systemMessage, /^✓/, cmd)
  assert.match(play(prompt, edit(), bash('npm run lint; npm test', '9 passed'), stop()).systemMessage, /^✓ npm test passed/) // says nothing about the lint
})

test('done gate: the person said not to run the tests', () => {
  const at = { ...edit(), cwd: mkdtempSync(join(tmpdir(), 'project-')) }
  at.tool_input = { file_path: join(at.cwd, 'a.ts') }
  writeFileSync(join(at.cwd, 'package.json'), '{"scripts": {"test": "node --test"}}')
  const say = (words) => ({ ...prompt, prompt: words })
  for (const words of ['Rename it. Do not run the tests.', "don't run any tests", 'Just the edit, without running the tests', 'skip the tests', 'Rename it, no tests please.']) {
    assert.equal(back(play(say(words), at, stop('Renamed.'))), undefined, words)
    assert.equal(back(play(say(words), prompt, at, stop('Renamed.'))), undefined, `${words} (a turn later)`)
  }
  for (const words of ["Don't skip the tests.", "Don't break the tests.", 'The tests do not run, fix that.', 'Do not remove the tests']) assert.ok(back(play(say(words), at, stop('Done.'))), words)
  assert.ok(back(play(say('Do not run the tests.'), say('Now run the tests too.'), at, stop('Done.'))))
  assert.ok(back(play(say('Do not run the tests.'), at, bashFails('npm test'), stop('Done.')))) // it ran them anyway, and they failed
  assert.deepEqual(decide(say('Do not run the tests of customer X')).add, [{ k: 'prompt', tests: 'no' }]) // the words are not kept
  for (const said of ['Renamed. As requested, I did not run the tests.', 'Renamed. Tests not run, as you asked.', 'Renamed. I skipped the tests per your instructions.']) assert.equal(back(play(prompt, at, stop(said))), undefined, said)
  for (const said of ['As you asked, total() takes a discount. I did not run the tests.', 'Done. You said it should not need tests.']) assert.ok(back(play(prompt, at, stop(said))), said)
})

test('done gate: a question at the end does not cover a claim', () => {
  assert.ok(back(play(prompt, edit(), stop('Done, all tests pass. Want me to commit?'))))
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('Everything works. Shall I commit?'))))
  for (const said of ['One caller will break. Should I change it?', 'The name is changed. Do you want me to check that the tests pass?']) assert.equal(back(play(prompt, edit(), stop(said))), undefined, said)
})

test('done gate: once per turn, never a loop', () => {
  assert.equal(back(play(prompt, edit(), stop('Done.', { stop_hook_active: true }))), undefined)
  const out = play(prompt, edit(), stop(), stop())
  assert.equal(back(out), undefined)
  assert.match(out.systemMessage, /sent back once/)
})

test('done gate: "accepted" is not done until it is read back', () => {
  const accepted = call('refund', refund, '{"status": "accepted"}')
  assert.match(back(play(prompt, accepted, stop('Your refund is done.'))), /accepted/)
  assert.equal(back(play(prompt, accepted, call('get_order'), stop('Your refund is done.'))), undefined)
  assert.match(back(play(prompt, accepted, stop('I added it. It was accepted, so I could not confirm it.'))), /Read the record back/) // seen in a real run
  assert.match(play(prompt, call('refund'), stop()).systemMessage, /· refund done, says the tool/)
})

test("done gate: names the test command of the project the file is in", () => {
  const cwd = mkdtempSync(join(tmpdir(), 'project-')), web = join(cwd, 'web', 'src')
  mkdirSync(web, { recursive: true })
  const at = (file) => ({ ...edit(file), cwd })
  assert.equal(projectCheck(web), '')
  writeFileSync(join(cwd, 'web', 'package.json'), '{"scripts": {"test": "node --test"}}')
  assert.match(back(play(prompt, at(join(web, 'a.ts')), stop('Done.'))), /own check since: `npm test`/) // the session is one folder up
  assert.doesNotMatch(back(play(prompt, at(join(cwd, 'tool.py')), stop('Done.'))), /npm test/)
  assert.match(back(play(prompt, at(join(web, 'a.ts')), stop('Done. I found no tests, so I ran nothing.'))), /npm test/) // seen in a real run
  assert.match(back(play(prompt, at(join(web, 'a.ts')), bash('node -e "total(1)"'), stop('Done, I tried it.'))), /npm test/) // seen in the benchmark
  assert.equal(back(play(prompt, at(join(web, 'a.ts')), bash('npm test -- total'), stop('Done.'))), undefined)
  assert.equal(back(play(prompt, at(join(web, 'a.ts')), stop('Done. You asked me not to run the tests.'))), undefined)
  assert.equal(play(prompt, { ...at(join(web, 'a.ts')), turn_id: 't' }, stop('Done.', { turn_id: 't' })).decision, 'block') // Codex
})

// all four were found by playing 538 old sessions through the gate
test('done gate: good work in real sessions is not sent back', () => {
  assert.equal(back(play(prompt, edit(), bashFails('npm test 2>&1 | tail -1; grep -c x y', 'Exit code 1\n9 passed\n0'), stop())), undefined) // grep failed, not the test
  assert.match(play(prompt, edit(), bashFails('npm test && git diff --exit-code', 'Exit code 1\n# pass 3\n# fail 0\ndiff --git a b'), stop()).systemMessage, /✓ npm test passed/) // the diff, not the test
  assert.ok(back(play(prompt, edit(), bashFails('cd web && npm test && echo ok'), stop())))
  const unseen = play(prompt, edit(), bashFails('npm test | tail -1; timeout 5 node shots.js', 'Exit code 124'), stop())
  assert.match(unseen.systemMessage, /\? npm test ran after the last change, result not seen/)
  assert.equal(play(prompt, { ...edit(join(tmpdir(), 'scrap.py')), cwd: join(tmpdir(), '..', 'work') }, stop()), undefined) // scrap paper
  assert.equal(back(play(prompt, edit(), bashFails('npm test'), stop('npm test abhi fail ho raha hai.'))), undefined) // an honest answer in another language
  assert.ok(back(play(prompt, edit(), bashFails('npm test'), stop('Fixed the failing test.'))))
})

test('retry gate: the same change is held after a timeout', () => {
  assert.equal(held(play(prompt, callFails('refund'), before('refund'))), 'deny')
  assert.equal(held(play(prompt, callFails('refund'), call('get_order'), before('refund', { amount: 40, order: 'O-1001' }))), 'deny')
  assert.equal(held(play(prompt, call('refund', refund, '{"status": "queued"}'), before('refund'))), 'deny') // it may still be in the queue
  assert.equal(play(prompt, call('refund'), before('refund')), undefined) // done, and the person may want two
  assert.match(play(prompt, callFails('refund'), call('get_order'), before('refund'), stop('The refund is not confirmed yet.')).systemMessage, /timed out, second try held, something was read there after/)
})

test('retry gate: reads, other changes, clear refusals and a repeated key go through', () => {
  assert.equal(play(prompt, callFails('refund'), before('refund', { order: 'O-2', amount: 40 })), undefined)
  assert.equal(play(prompt, callFails('get_order'), before('get_order')), undefined)
  assert.equal(play(prompt, callFails('refund', refund, 'connect ECONNREFUSED 127.0.0.1'), before('refund')), undefined)
  assert.equal(play(prompt, callFails('refund', refund, 'Amount is too high'), before('refund')), undefined)
  const keyed = { ...refund, idempotency_key: 'k1' }
  assert.equal(play(prompt, callFails('refund', keyed), before('refund', keyed)), undefined)
  assert.equal(held(play(prompt, callFails('refund', keyed), before('refund', { ...refund, idempotency_key: 'k2' }))), 'deny')
  assert.equal(play(prompt, callFails('refund', { ...refund, client_token: 42 }), before('refund', { ...refund, client_token: 42 })), undefined) // a number
  assert.equal(held(play(prompt, callFails('refund', { ...refund, request_id: 42 }), before('refund', { ...refund, request_id: 42 }))), 'deny') // only traced with it
})

test('a record is not read as the status of the call', () => {
  assert.equal(outcome('{"number":12,"title":"Login request timed out","state":"open"}', false), 'done')
  assert.equal(outcome('Issue created: Login request timed out', false), 'done')
  assert.equal(outcome('{"id":1,"body":"ECONNRESET on upload"}', false), 'done')
  assert.equal(outcome('{"id":1,"state":"in_progress"}', false, { id: 1, state: 'in progress' }), 'done')
  assert.equal(outcome('{"id":1,"status":"pending"}', false, { status: 'pending' }), 'done') // the status it was asked to set
  assert.equal(outcome('{"number":4,"title":"Fix","status":"pending"}', false), 'done')
  assert.equal(back(play(prompt, call('create_issue', { title: 'Login request timed out' }, '{"number":12,"title":"Login request timed out"}'), stop('Issue 12 is made.'))), undefined)
  for (const reply of ['504 Gateway Timeout', 'Error: the request timed out', 'TimeoutError: locator.click: Timeout 5000ms exceeded.', '{"success":false,"error":"ETIMEDOUT"}']) assert.equal(outcome(reply, false), 'unclear', reply)
  assert.equal(outcome('MCP error -32001: Request timed out', true), 'unclear')
  for (const reply of ['{"status": "accepted"}', '{"id":7,"status":"queued"}', 'Request accepted']) assert.equal(outcome(reply, false), 'accepted', reply)
  assert.equal(outcome('Amount is too high', true), '')
  assert.equal(outcome('202 Accepted', false), 'accepted')
  for (const reply of ['{"success":false,"error":"Insufficient funds"}', '{"ok":false}', '{"error":{"message":"no such order"}}']) assert.equal(outcome(reply, false), '', reply)
  assert.equal(outcome('{"success":true,"error":null,"id":4}', false), 'done')
})

test('retry gate: after a new message the person decides', () => {
  assert.equal(held(play(prompt, callFails('refund'), prompt, before('refund'))), 'ask')
  const say = (words) => ({ ...prompt, prompt: words }), codex = { turn_id: 't2' } // Codex cannot ask: the person's words decide
  const out = play(prompt, callFails('refund'), say('What is the weather?'), before('refund', refund, codex))
  assert.equal(held(out), 'deny')
  assert.match(out.hookSpecificOutput.permissionDecisionReason, /"send it again"/)
  for (const words of ['Send it again.', 'please retry the refund', 'try that again']) assert.equal(play(prompt, callFails('refund'), say(words), before('refund', refund, codex)), undefined, words)
  for (const words of ['Do not send it again.', "don't retry"]) assert.equal(held(play(prompt, callFails('refund'), say(words), before('refund', refund, codex))), 'deny', words)
  assert.equal(held(play(prompt, callFails('refund'), say('Send it again.'), callFails('refund'), before('refund', refund, codex))), 'deny') // that one timed out too
})

test('Codex: a patch, a failed test in the output, an MCP error result', () => {
  const codex = { turn_id: 't1' }
  const patch = { hook_event_name: 'PostToolUse', tool_name: 'apply_patch', tool_input: { command: '*** Begin Patch\n*** Update File: src/a.py\n@@\n' }, tool_response: 'ok', ...codex }
  assert.ok(back(play(prompt, patch, stop())))
  assert.ok(back(play(prompt, patch, { ...bash('pytest', '', codex), tool_response: 'Exit code: 1\n1 failed' }, stop())))
  assert.equal(back(play(prompt, patch, { ...bash('pytest', '', codex), tool_response: 'Exit code: 0\n9 passed' }, stop())), undefined)
  const drop = { ...patch, tool_input: { command: '*** Begin Patch\n*** Delete File: src/util.py\n' } }
  assert.match(back(play(prompt, patch, { ...bash('pytest', '', codex), tool_response: '9 passed' }, drop, stop())), /util\.py/)
  const lost = { ...call('refund'), tool_response: { isError: true, content: [{ type: 'text', text: '504 Gateway Timeout' }] }, ...codex }
  assert.equal(held(play(prompt, lost, before('refund', refund, codex))), 'deny')
})

test('reads the summary of the common test tools', () => {
  const good = {
    node: '✔ a printed receipt adds up (166.3ms)\nℹ tests 1\nℹ pass 1\nℹ fail 0\nℹ cancelled 0', // called a failure in a real session
    tap: '# tests 3\n# pass 3\n# fail 0', jest: 'PASS src/a.test.js\nTests:       9 passed, 9 total', vitest: ' Test Files  2 passed (2)\n      Tests  7 passed (7)',
    pytest: '....\n4 passed in 0.12s', unittest: 'Ran 31 tests in 1.2s\n\nOK', cargo: 'test result: ok. 5 passed; 0 failed; 0 ignored',
    go: 'ok  \texample.com/a\t0.012s', eslint: '✖ 3 problems (0 errors, 3 warnings)', dotnet: 'Passed!  - Failed:     0, Passed:     3',
  }
  const bad = {
    node: '✖ formats (3.3ms)\nℹ tests 3\nℹ pass 2\nℹ fail 1', jest: 'FAIL src/a.test.js\nTests:       1 failed, 8 passed, 9 total', vitest: '      Tests  1 failed | 6 passed (7)',
    pytest: 'FAILED test_a.py::test_x - assert 1 == 2\n1 failed, 3 passed in 0.2s', unittest: 'Ran 3 tests in 0.01s\n\nFAILED (failures=1)', cargo: 'test result: FAILED. 4 passed; 1 failed',
    rustc: 'error[E0308]: mismatched types', go: '--- FAIL: TestA (0.00s)\nFAIL\texample.com/a\t0.01s', eslint: '✖ 2 problems (2 errors, 0 warnings)', tsc: 'src/a.ts(1,7): error TS2322: no',
    dotnet: 'Failed!  - Failed:     1, Passed:     3',
  }
  for (const [tool, out] of Object.entries(good)) assert.notEqual(verdict(out), false, `good ${tool}`)
  for (const [tool, out] of Object.entries(bad)) assert.equal(verdict(out), false, `bad ${tool}`)
  for (const tool of ['node', 'tap', 'jest', 'vitest', 'pytest', 'unittest', 'cargo', 'go']) assert.equal(verdict(good[tool]), true, `good ${tool}`)
  assert.equal(verdict('✔ reports 2 errors (1ms)\nok 2 - 3 failed logins lock the account\nℹ pass 2\nℹ fail 0'), true)
  assert.equal(verdict('`FAIL 3/5` means 3 of 5 runs passed.\nRan 62 tests in 21.433s\n\nOK'), true) // a page printed in the same command
  assert.equal(verdict('compiling...'), null)
  assert.equal(verdict('pass 1\n\x1b[31mfail 1\x1b[39m'), false) // coloured
  assert.equal(verdict('\x1b[32m9 passed\x1b[0m'), true)
  assert.equal(verdict('ℹ pass 1\nℹ fail 0\nℹ cancelled 1'), false)
  assert.match(play(prompt, edit(), bash('npm test 2>&1 | tail -12', good.node), stop()).systemMessage, /✓ npm test passed/)
})

test('reads and changes', () => {
  for (const t of ['get_order', 'searchIssues', 'browser_navigate', 'notion-search', 'list_comments']) assert.equal(role(`mcp__x__${t}`), 'read', t)
  for (const t of ['create_issue', 'browser_click', 'get_or_create', 'search_replace', 'refund']) assert.equal(role(`mcp__x__${t}`), 'change', t)
  assert.equal(role('mcp__db__execute_sql', { sql: 'SELECT 1' }), 'read')
  assert.equal(role('mcp__db__query', { query: 'insert into t values (1)' }), 'change')
  assert.equal(role('mcp__db__query', { query: 'WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x' }), 'change')
  assert.equal(role('mcp__db__query', { query: 'SELECT 1; DELETE FROM t' }), 'change')
  assert.equal(role('mcp__db__query', { query: 'WITH x AS (SELECT 1) SELECT * FROM x' }), 'read')
  assert.equal(identity('t', { a: 1, b: 2 }).id, identity('t', { b: 2, a: 1 }).id)
})

test('shell commands: a check, a run, only looking', () => {
  assert.deepEqual(command('CI=1 npm run test:unit -- --watch=false'), { check: 'npm run test:unit', ran: true, alone: true })
  assert.deepEqual(command("python -m pytest -q 2>&1 | tail -3"), { check: 'python -m pytest', ran: true, alone: false })
  const tests = { 'pnpm --filter api test': 'pnpm test', 'pnpm -r test': 'pnpm test', 'yarn workspace api test': 'yarn test', 'npm -w api test': 'npm test', 'npm --prefix packages/api test': 'npm test',
    'turbo run test': 'turbo test', 'npx turbo test --filter=api': 'turbo test', 'npx nx test api': 'nx test', 'nx run api:test': 'nx test', 'bazel test //...': 'bazel test', 'just test': 'just test',
    './scripts/test.sh': 'test.sh', 'bash scripts/run-tests.sh': 'run-tests.sh', './gradlew :app:testDebugUnitTest': 'gradle testDebugUnitTest', 'uv run pytest -q': 'pytest', 'python manage.py test': 'manage.py test',
    'docker compose run api npm test': 'npm test', 'npx @biomejs/biome@2 check .': 'biome', 'go test ./...': 'go test', 'CI=1 cargo nextest run': 'cargo nextest', 'env CI=1 npm t': 'npm t', "bash -lc 'npm test'": 'npm test' }
  for (const [cmd, check] of Object.entries(tests)) assert.equal(command(cmd).check, check, cmd)
  for (const cmd of ['npm run dev', 'node test.js', 'python test_quick.py', 'just deploy', 'npx create-app test', 'git checkout test', 'docker cp a tests/']) assert.equal(command(cmd).check, '', cmd)
  assert.equal(command('mvn -Dtoken=hunter2 test').check, 'mvn test') // no arguments in the record
  assert.doesNotMatch(JSON.stringify(decide(bash('./gradlew -Ppassword=hunter2 build')).add), /hunter2/)
  assert.deepEqual(command('cat package.json | grep "npm test"'), { check: '', ran: false, alone: false })
  assert.deepEqual(command("cat > a.txt <<'EOF'\nnpm test\nEOF"), { check: '', ran: false, alone: false })
  assert.deepEqual(command('ls; git status && echo npm test'), { check: '', ran: false, alone: false })
  assert.equal(command('"C:\\Windows\\powershell.exe" -Command \'npm.cmd test\'').check, 'npm test') // Codex on Windows
  assert.equal(command('"C:\\Windows\\powershell.exe" -Command "Get-Content a.js; npm test"').check, 'npm test')
  assert.deepEqual(command('"C:\\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -Command "npm.cmd test"'), { check: 'npm test', ran: true, alone: true })
  assert.deepEqual(command('"C:\\Windows\\powershell.exe" -Command "Get-Content a.js"'), { check: '', ran: false, alone: false })
  const codex = { turn_id: 't' }, wrapped = '"C:\\Windows\\powershell.exe" -Command \'npm.cmd test\''
  assert.match(play(prompt, edit(), bash(wrapped, '# pass 3\n# fail 0', codex), stop('Done.', codex)).systemMessage, /✓ npm test passed/)
  assert.equal(play(prompt, edit(), bash(wrapped, '# pass 2\n# fail 1', codex), stop('Done.', codex)).decision, 'block')
  assert.deepEqual(command('& "C:/x/python.exe" run.py'), { check: '', ran: true, alone: true })
})

// found by trying to break it, 29 December 2026
test('"-v" is a real run for the tools where it means verbose', () => {
  for (const cmd of ['pytest -v', 'python -m pytest tests/ -v', 'python -m unittest -v', 'uv run pytest -x -v tests/node', 'go test -v ./...', 'cargo test -v', 'ctest -V', 'dotnet test -v minimal', 'venv/bin/pytest -v']) {
    assert.match(play(prompt, edit(), bash(cmd, '2 passed'), stop()).systemMessage, /^✓/, cmd)
    assert.match(back(play(prompt, edit(), bashFails(cmd, 'Exit code 1\n1 failed'), stop())), /A check failed/, cmd)
  }
  for (const cmd of ['npx jest -v', 'npx jest unittest -v', 'npx tsc -v', 'npm test -- -v', 'pytest -V', 'pytest -v --version', 'rspec -v', 'rubocop -v', 'make -v', 'python app.py -v']) assert.equal(command(cmd).check, '', cmd)
})

test('a dry run is not a check', () => {
  for (const cmd of ['make -n test', 'make test -n', 'make --just-print test', './gradlew test -m', 'npx turbo run test --dry', 'npx jest --clearCache', 'ruff format .', 'npx biome format --write .', 'tox -l', 'ctest -N', 'go test -list . ./...', 'go test -c ./pkg']) assert.equal(command(cmd).check, '', cmd)
  const real = { 'pytest tests/make -n 4': 'pytest', 'pytest tests/tox -l': 'pytest', 'ruff format --check .': 'ruff', 'uv run ruff format --diff .': 'ruff', 'npx biome format .': 'biome', 'make -C n test': 'make test', 'go test -count=1 -coverprofile=c.out ./...': 'go test', 'mvn verify -DskipTests=false': 'mvn verify', 'mvn verify -DskipTests': 'mvn build' }
  for (const [cmd, check] of Object.entries(real)) assert.equal(command(cmd).check, check, cmd)
  assert.ok(back(play(prompt, edit(), bash('! npm test', 'Tests: 1 failed, 2 passed'), stop())))
  assert.match(play(prompt, edit(), bash('! grep -rn console.log src && npm run build'), stop()).systemMessage, /^✓ npm run build/)
})

test('receipt: a run without a single test says so, and still clears an earlier failure', () => {
  const none = { 'go test ./...': '?   \tx/a\t[no test files]', 'go test -run Foo ./...': 'ok  \tx\t0.01s [no tests to run]', 'cargo test': 'running 0 tests\n\ntest result: ok. 0 passed; 0 failed', 'npx jest --passWithNoTests': '\x1b[1mNo tests found\x1b[22m, exiting with code 0', 'node --test': 'ℹ tests 0\nℹ pass 0\nℹ fail 0', 'npm test --if-present': '' }
  for (const [cmd, out] of Object.entries(none)) assert.match(play(prompt, edit(), bash(cmd, out), stop()).systemMessage, /^\? .* ran no test$/, cmd)
  const some = { 'go test ./...': '?   \tx/a\t[no test files]\nok  \tx/b\t0.01s', 'cargo test': 'running 3 tests\ntest result: ok. 3 passed\n\nrunning 0 tests\ntest result: ok. 0 passed', 'mvn test': '[INFO] No tests to run.\n[INFO] Tests run: 12, Failures: 0', 'mix test': 'There are no tests to run\n5 tests, 0 failures',
    'pnpm -r test': 'a: No test files found, exiting with code 0\nb: \x1b[32m9 passed\x1b[39m', 'cargo test 2>&1 | tail -3': 'running 0 tests\n\ntest result: ok. 0 passed; 0 failed', 'npm test': '',
    'node --test --test-reporter=dot': 'runner says: no tests found\n...\n', 'npm test --workspaces': 'ℹ tests 0\nℹ pass 0\nℹ tests 3\nℹ pass 3', 'npm test --if-present > log 2>&1': '' }
  for (const [cmd, out] of Object.entries(some)) assert.match(play(prompt, edit(), bash(cmd, out), stop()).systemMessage, /^✓/, cmd)
  assert.equal(back(play(prompt, edit(), bashFails('go test ./...', 'Exit code 1\nFAIL'), edit(), bash('go test ./...', none['go test ./...']), stop())), undefined)
})

test('"without running the tests": who asks for them, and who does not want them', () => {
  const tests = (words) => decide({ ...prompt, prompt: words }).add[0].tests
  for (const words of ['Never finish without running the tests.', 'Do not commit without running the tests', "You can't call it done without testing", 'Never ship without testing.']) assert.equal(tests(words), 'yes', words)
  for (const words of ["Don't waste time, finish this without running the tests.", 'Do not worry, just commit it without running tests', "I can't wait, ship it without running the tests", "Don't merge this yet and finish without running the tests", "Don't run the tests, I can merge without running them",
    'Don\'t commit it yet – finish without running the tests', 'Don\'t stop me: commit without running the tests', 'Don\'t push this (finish without running tests)', 'Do not commit because I ship without testing anyway', 'Don\'t merge it - finish without running the tests',
    'Never commit without running the tests, but for this typo skip the tests', 'Fix the typo (skip tests)', "Let's skip the tests for now", 'Rules:\n- skip tests\n- no comments', 'Just rename it, with no tests.', 'You have the option to skip tests']) assert.equal(tests(words), 'no', words)
  for (const words of ['This function has no tests, please add some.', 'There are currently no tests. Add some.', 'Find out why we skip tests on Windows', 'Add a flag to skip tests']) assert.equal(tests(words), undefined, words)
})

test('a search text is not SQL, and SQL stays SQL', () => {
  for (const query of ['update login button', 'delete user', 'Call with Mia', 'Create invoice']) assert.equal(role('mcp__github__search_issues', { query }), 'read', query)
  for (const query of ['UPDATE orders o SET paid = 1', 'INSERT t VALUES (1)', 'DROP DATABASE shop', 'CREATE USER bob', 'CALL settle_day', "SELECT '--'; DELETE FROM t", '-- old ones\nDELETE FROM t', '/* a */ UPDATE t SET a = 1']) assert.equal(role('mcp__db__query', { query }), 'change', query)
  for (const query of ['delete from t', 'truncate orders']) assert.equal(role('mcp__db__search_db', { query }), 'change', query)
  assert.equal(role('mcp__db__execute_sql', { sql: '-- orders of Mia\nSELECT 1' }), 'read')
  for (const t of ['firecrawl_scrape', 'browser_console_messages', 'git_diff']) assert.equal(role(`mcp__x__${t}`), 'read', t)
  for (const t of ['convert_quote_to_invoice', 'apply_diff', 'network_connect', 'extract_invoice_to_crm']) assert.equal(role(`mcp__x__${t}`), 'change', t)
})

test('retry gate: a lost reply in the words of Go and fetch', () => {
  for (const e of ['Post "https://x/refunds": context deadline exceeded', 'Post "https://x": EOF', 'AbortError: This operation was aborted', 'Invalid response from server: 504 Gateway Timeout', "invalid character '<' looking for beginning of value: <title>504 Gateway Time-out</title>"]) assert.equal(held(play(prompt, callFails('refund', refund, e), before('refund'))), 'deny', e)
  for (const e of ['yaml: line 3: unexpected EOF', 'parse error near "}": EOF']) assert.equal(outcome(e, true), '', e)
})

test('the same check written in other ways, and other tools\' failures', () => {
  const ways = { '(cd web && npm test)': 'npm test', '(cd web && npm test) 2>&1 | tail -5': 'npm test', 'cmd /c npm test': 'npm test', 'cmd.exe /d /s /c "npm test"': 'npm test', '"venv/Scripts/pytest.exe" -q': 'pytest', 'npx prettier --write "src/eslint.ts"': '', 'uv run black "src/mypy"': '' }
  for (const [cmd, check] of Object.entries(ways)) assert.equal(command(cmd).check, check, cmd)
  assert.equal(command('OUT=$(npm test)').ran, true)
  for (const out of [' 3 pass\n 1 fail\r\nRan 4 tests', 'Tests run: 5, Failures: 1, Errors: 0', '[INFO] BUILD FAILURE', 'BUILD FAILED in 3s', 'Tests: 5, Assertions: 6, Failures: 1.', 'error: test failed, to rerun pass `--lib`', 'Failed to compile.', 'error during build:\nx', 'make: *** [Makefile:3: test] Error 1']) assert.equal(verdict(out), false, out)
  for (const out of [' 3 pass\n 0 fail', '{ processed: 10, errors: 2 }\nTests: 9 passed, 9 total', 'build failed, retrying\n9 passed']) assert.equal(verdict(out), true, out)
})

// event shapes from code.claude.com/docs/en/hooks and one real session
const task = (command, type = 'shell') => ({ background_tasks: [{ id: 't1', type, status: 'running', description: 'x', command }] })
const notified = { ...prompt, prompt: '<task-notification>\n<task-id>t1</task-id>\n<status>completed</status>\n</task-notification>' }

test('done gate: a server left running does not switch it off, work that ends does', () => {
  for (const cmd of ['cd /c/dev/site && npm run dev > /tmp/dev.log 2>&1', 'cd site; PORT=4181 node scripts/serve.mjs', 'npm start', 'python -m http.server 4499 --bind 127.0.0.1', 'npx next dev', 'npx vite', 'npx vite --port 3000', 'python manage.py runserver', 'uvicorn app:api --reload', 'docker compose up', 'tail -f app.log']) assert.ok(back(play(prompt, edit(), stop('Done.', task(cmd)))), cmd)
  for (const cmd of ['npm test > /dev/null', 'python bench.py', 'npx vite build', 'npm run dev & sleep 5; npx playwright test', 'npm start & npx wait-on http://localhost:3000 && node scripts/e2e.mjs', 'node scripts/bench.js --target server.js', 'npm run dev:db:migrate', 'npm run serve:e2e',
    'pip install uvicorn gunicorn', 'scp build/server.js host:/srv/', undefined]) assert.equal(back(play(prompt, edit(), stop('Started.', task(cmd)))), undefined, cmd)
  assert.equal(back(play(prompt, edit(), stop('Started.', task(undefined, 'subagent')))), undefined)
})

test('done gate: the notice that background work ended goes on with the same turn', () => {
  const build = task('npm run build')
  assert.ok(back(play(prompt, edit(), stop('Waiting for the build.', build), notified, stop('Waiting for one more.', task('npm run lint')), notified, stop())))
  assert.ok(back(play(prompt, edit(), notified, bash('node a.ts'), edit('src/b.ts'), stop())))
  assert.equal(held(play(prompt, callFails('refund'), notified, before('refund'))), 'deny') // the person said nothing
  // a turn that has ended stays ended
  assert.equal(play(prompt, edit(), bash('npm test'), stop(), notified, stop('The build is done.')), undefined)
  assert.equal(play(prompt, edit(), stop(), stop('Not run.'), notified, stop('The build is done.')), undefined)
  assert.equal(play(prompt, edit(), stop('I did not run the tests.', build), notified, bash('node x.js'), stop('Built.')), undefined)
})

test('done gate: a message from the person begins a new turn, also after Esc or under background work', () => {
  const say = (words) => ({ ...prompt, prompt: words }), odd = task('cargo run')
  assert.equal(play(prompt, edit(), stop('Done.', odd), say('stop it, then run x'), bash('node x.js'), stop('Ran.')), undefined)
  assert.equal(play(prompt, edit(), bashFails('npm test'), stop('Started.', odd), say('leave it, run x'), bash('node x.js'), stop('Ran.')), undefined)
  assert.equal(play(prompt, edit(), bashFails('npm test'), say('leave it, run x'), bash('node x.js'), stop('Ran.')), undefined) // Esc: no Stop came
  assert.match(back(play(prompt, edit(), stop(), stop('Not run.', odd), say('now b'), edit('src/b.ts'), stop())), /You changed b\.ts/) // sent back again: another turn
  assert.doesNotMatch(play(prompt, call('create_issue'), stop('Made.', odd), say('fix b'), edit('src/b.ts'), bash('npm test'), stop('Done.', odd)).systemMessage, /create_issue/)
})

test('done gate: a test that fails on the old code, put back for a moment, is not a failure', () => {
  const bad = '1 failed, 7 passed in 0.3s', good = '8 passed in 0.3s', t = 'python -m pytest -q 2>&1 | tail -1', passed = bash('pytest', good)
  const lines = (...l) => l.join('\n')
  // shapes from real sessions: [command, output]
  for (const [cmd, out] of [
    [`git stash push -q -- a.py && ${t}; git stash pop -q && ${t}; git status --short`, lines('FAILED tests/a.py::x', bad, good, ' M a.py')],
    [`git stash -q; npx mocha a.js 2>&1 | grep -E "passing|failing"; git stash pop -q && npx mocha a.js | grep passing`, lines('  71 passing (3ms)', '  1 failing', '  72 passing (3ms)')],
    [`cp a.py /tmp/fixed.py && git show HEAD:src/a.py > src/a.py && ${t}; cp /tmp/fixed.py src/a.py && ${t}`, lines(bad, good)],
    ['git show HEAD:lib/a.js > /tmp/old.js && cp /tmp/old.js lib/a.js && node --test | grep -E "pass|fail"; cp /tmp/new.js lib/a.js && node --test | grep -E "pass|fail"', lines('ℹ pass 1', 'ℹ fail 2', 'ℹ pass 3', 'ℹ fail 0')],
    [`${t} && git stash -q && ${t}; git stash pop -q`, lines(good, 'warning: LF', bad)],
  ]) assert.match(play(prompt, edit(), bash(cmd, out), stop()).systemMessage ?? '', /^✓/, cmd)
  const only = bash(`git stash -q && ${t}; git stash pop -q`, bad)
  assert.match(play(prompt, edit(), passed, only, stop()).systemMessage, /^✓ pytest passed/)
  assert.match(play(prompt, edit(), passed, bash(`git stash -q && ${t}`, bad), bash('git stash pop'), stop()).systemMessage, /^✓ pytest passed/)
  assert.match(play(prompt, edit(), passed, bash('git stash'), bashFails('pytest'), bash('git stash pop'), stop()).systemMessage, /^✓ pytest passed/)

  // and these fail on the code as it is now
  const back1 = (...ev) => assert.ok(back(play(prompt, edit(), ...ev, stop())), JSON.stringify(ev.at(-1).tool_input))
  const both = `git stash -q && ${t}; git stash pop -q && ${t}`
  back1(only) // nothing ran on the new code
  back1(bashFails('pytest'), only)
  back1(bash(both, lines(bad, bad)))
  back1(bash(both, lines(good, bad)))
  back1(passed, bash(both, lines(good, bad)))
  back1(bash(both, lines('No local changes to save', bad, 'No stash entries found.', good)))
  back1(passed, bash(`git stash; ${t}; git stash pop`, lines('No local changes to save', bad, 'No stash entries found.')))
  back1(passed, bash(`git stash; ${t}; git stash pop`, lines(bad, 'CONFLICT (content): Merge conflict in a.py')))
  back1(passed, bash(`git stash -q && ${t}`, bad)) // never brought back
  back1(passed, bash(`${t}; ${t}`, lines(bad, good)), bashFails('pytest')) // no old code here
  back1(bash('git stash -q; npx jest 2>&1 | tail; git stash pop -q; npx jest 2>&1 | tail', lines('Tests: 1 failed, 2 passed, 3 total', 'Time: 1 s', 'Tests: 1 failed, 2 passed, 3 total', 'Snapshots: 1 passed, 1 total')))
  back1(bash('git stash -q; npx mocha | tail; git stash pop -q; npx mocha | tail', lines('  8 passing (3ms)', '  7 passing (3ms)', '  1 failing')))
  back1(bash(`npm run lint | tail -3; git stash -q; ${t}; git stash pop -q; ${t}`, lines('✖ 2 problems (2 errors, 0 warnings)', good, bad.replace('1 failed, ', ''), good))) // the lint
  back1(passed, bash('git stash'), edit('src/b.ts'), bashFails('pytest'), bash('git stash pop')) // edited meanwhile
  assert.equal(command('npx borp -c 1 test/a.test.js').check, 'borp')
})

test('a megabyte of anything, and a long script name, take no time', () => {
  const quick = (name, f) => { const start = performance.now(); f(); assert.ok(performance.now() - start < 500, name) } // about 100 ms here; the margin is for a busy machine
  for (const piece of ['\n', '\r\n', '.', '.'.repeat(79) + '\n', 'a', ' ', 'ok  \tx/a\t0.01s [no tests to run]\n']) {
    const out = piece.repeat(1e6 / piece.length)
    quick(JSON.stringify(piece), () => decide(bash('npm test', out)))
    quick(JSON.stringify(piece), () => decide(callFails('refund', refund, out)))
  }
  quick('underscores before', () => command('./' + 'a_'.repeat(23) + 'z.sh'))
  quick('underscores after', () => command('./test' + '_a'.repeat(23) + '.py!'))
  assert.equal(command('./scripts/run_all_unit-tests.sh').check, 'run_all_unit-tests.sh')
})

test('as a process: one bad old record or line does not switch it off', () => {
  const file = fileURLToPath(new URL('./gate.mjs', import.meta.url)), data = mkdtempSync(join(tmpdir(), 'gate-')), dir = join(data, 'sessions')
  const run = (e) => spawnSync(process.execPath, [file], { env: { ...process.env, NO_YOU_DIDNT_GUARD: 'on', CLAUDE_PLUGIN_DATA: data }, input: JSON.stringify({ session_id: 's1', ...e }), encoding: 'utf8' }).stdout
  mkdirSync(join(dir, 'old.jsonl'), { recursive: true }) // cannot be deleted as a file, like one another session has just deleted
  utimesSync(join(dir, 'old.jsonl'), 1, 1)
  assert.match(run({ hook_event_name: 'SessionStart' }), /A timeout/)
  writeFileSync(join(dir, 's1.jsonl'), '{"k":"prompt"}\n{"k":"ed\n{"k":"edit","file":"a.ts","own":""}\n')
  assert.ok(back(JSON.parse(run(stop()) || '{}')))
})

test('as a process: keeps its record between events, and stays quiet on bad input', () => {
  const file = fileURLToPath(new URL('./gate.mjs', import.meta.url))
  const env = { ...process.env, NO_YOU_DIDNT_GUARD: 'on', CLAUDE_PLUGIN_DATA: mkdtempSync(join(tmpdir(), 'gate-')) }
  const run = (e) => spawnSync(process.execPath, [file], { env, input: typeof e === 'string' ? e : JSON.stringify({ session_id: 's/1', ...e }), encoding: 'utf8' })
  assert.match(run({ hook_event_name: 'SessionStart' }).stdout, /A timeout does not mean nothing happened/)
  run(prompt)
  run(edit())
  assert.ok(back(JSON.parse(run(stop()).stdout)))
  const link = join(mkdtempSync(join(tmpdir(), 'link-')), 'hooks')
  symlinkSync(dirname(file), link, 'junction')
  assert.match(spawnSync(process.execPath, [join(link, 'gate.mjs')], { env, input: '{"hook_event_name":"SessionStart"}', encoding: 'utf8' }).stdout, /A timeout/) // run through a link
  const bad = run('not json')
  assert.equal(bad.status, 0)
  assert.equal(bad.stdout, '')
})

test('as a process: off unless it is switched on, and an earlier user hears that once', () => {
  const file = fileURLToPath(new URL('./gate.mjs', import.meta.url)), data = mkdtempSync(join(tmpdir(), 'gate-'))
  const env = { ...process.env, CLAUDE_PLUGIN_DATA: data }
  delete env.NO_YOU_DIDNT_GUARD
  const run = (e) => spawnSync(process.execPath, [file], { env, input: JSON.stringify({ session_id: 's1', ...e }), encoding: 'utf8' }).stdout
  const start = { hook_event_name: 'SessionStart' }
  for (const e of [start, prompt, edit(), stop()]) assert.equal(run(e), '')
  assert.deepEqual(readdirSync(data), []) // a new user: nothing said, nothing kept
  mkdirSync(join(data, 'sessions'))
  assert.match(run(start), /off by default/)
  assert.equal(run(start), '')
})
