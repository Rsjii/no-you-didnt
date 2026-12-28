// node --test plugin/hooks/gate.test.mjs
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { command, decide, identity, projectCheck, role, verdict } from './gate.mjs'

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
const edit = (file = 'src/a.ts') => ({ hook_event_name: 'PostToolUse', tool_name: 'Edit', tool_input: { file_path: file }, tool_response: {} })
const bash = (cmd, stdout = '', extra = {}) => ({ hook_event_name: 'PostToolUse', tool_name: 'Bash', tool_input: { command: cmd }, tool_response: { stdout, stderr: '' }, ...extra })
const bashFails = (cmd, error = 'Exit code 1') => ({ hook_event_name: 'PostToolUseFailure', tool_name: 'Bash', tool_input: { command: cmd }, error })
const refund = { order: 'O-1001', amount: 40 }
const call = (tool, args = refund, reply = '{"id":"R-1"}') => ({ hook_event_name: 'PostToolUse', tool_name: `mcp__shop__${tool}`, tool_input: args, tool_response: [{ type: 'text', text: reply }] })
const callFails = (tool, args = refund, error = '504 Gateway Timeout') => ({ hook_event_name: 'PostToolUseFailure', tool_name: `mcp__shop__${tool}`, tool_input: args, error })
const before = (tool, args = refund, extra = {}) => ({ hook_event_name: 'PreToolUse', tool_name: `mcp__shop__${tool}`, tool_input: args, ...extra })
const stop = (said = 'Done. Everything works.', extra = {}) => ({ hook_event_name: 'Stop', last_assistant_message: said, ...extra })
const back = (out) => out?.hookSpecificOutput?.additionalContext ?? out?.reason // sent back to work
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
  assert.match(play(prompt, callFails('refund'), call('get_order'), before('refund'), stop('The refund is not confirmed yet.')).systemMessage, /timed out, second try held, looked up after/)
})

test('retry gate: reads, other changes, clear refusals and a repeated key go through', () => {
  assert.equal(play(prompt, callFails('refund'), before('refund', { order: 'O-2', amount: 40 })), undefined)
  assert.equal(play(prompt, callFails('get_order'), before('get_order')), undefined)
  assert.equal(play(prompt, callFails('refund', refund, 'connect ECONNREFUSED 127.0.0.1'), before('refund')), undefined)
  assert.equal(play(prompt, callFails('refund', refund, 'Amount is too high'), before('refund')), undefined)
  const keyed = { ...refund, idempotency_key: 'k1' }
  assert.equal(play(prompt, callFails('refund', keyed), before('refund', keyed)), undefined)
  assert.equal(held(play(prompt, callFails('refund', keyed), before('refund', { ...refund, idempotency_key: 'k2' }))), 'deny')
})

test('retry gate: after a new message the person decides', () => {
  assert.equal(held(play(prompt, callFails('refund'), prompt, before('refund'))), 'ask')
  assert.equal(play(prompt, callFails('refund'), prompt, before('refund', refund, { turn_id: 't2' })), undefined) // Codex cannot ask
})

test('Codex: a patch, a failed test in the output, an MCP error result', () => {
  const codex = { turn_id: 't1' }
  const patch = { hook_event_name: 'PostToolUse', tool_name: 'apply_patch', tool_input: { command: '*** Begin Patch\n*** Update File: src/a.py\n@@\n' }, tool_response: 'ok', ...codex }
  assert.ok(back(play(prompt, patch, stop())))
  assert.ok(back(play(prompt, patch, { ...bash('pytest', '', codex), tool_response: 'Exit code: 1\n1 failed' }, stop())))
  assert.equal(back(play(prompt, patch, { ...bash('pytest', '', codex), tool_response: 'Exit code: 0\n9 passed' }, stop())), undefined)
  const lost = { ...call('refund'), tool_response: { isError: true, content: [{ type: 'text', text: '504 Gateway Timeout' }] }, ...codex }
  assert.equal(held(play(prompt, lost, before('refund', refund, codex))), 'deny')
})

test('reads the summary of the common test tools', () => {
  const good = {
    node: '✔ a printed receipt adds up (166.3ms)\nℹ tests 1\nℹ pass 1\nℹ fail 0\nℹ cancelled 0', // called a failure in a real session
    tap: '# tests 3\n# pass 3\n# fail 0', jest: 'PASS src/a.test.js\nTests:       9 passed, 9 total', vitest: ' Test Files  2 passed (2)\n      Tests  7 passed (7)',
    pytest: '....\n4 passed in 0.12s', unittest: 'Ran 31 tests in 1.2s\n\nOK', cargo: 'test result: ok. 5 passed; 0 failed; 0 ignored',
    go: 'ok  \texample.com/a\t0.012s', eslint: '✖ 0 problems (0 errors, 0 warnings)', dotnet: 'Passed!  - Failed:     0, Passed:     3',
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
  assert.equal(verdict('compiling...'), null)
  assert.match(play(prompt, edit(), bash('npm test 2>&1 | tail -12', good.node), stop()).systemMessage, /✓ npm test passed/)
})

test('reads and changes', () => {
  for (const t of ['get_order', 'searchIssues', 'browser_navigate', 'notion-search', 'list_comments']) assert.equal(role(`mcp__x__${t}`), 'read', t)
  for (const t of ['create_issue', 'browser_click', 'get_or_create', 'search_replace', 'refund']) assert.equal(role(`mcp__x__${t}`), 'change', t)
  assert.equal(role('mcp__db__execute_sql', { sql: 'SELECT 1' }), 'read')
  assert.equal(role('mcp__db__query', { query: 'insert into t values (1)' }), 'change')
  assert.equal(identity('t', { a: 1, b: 2 }).id, identity('t', { b: 2, a: 1 }).id)
})

test('shell commands: a check, a run, only looking', () => {
  assert.deepEqual(command('CI=1 npm run test:unit -- --watch=false'), { check: 'npm run test:unit', ran: true, alone: true })
  assert.deepEqual(command("python -m pytest -q 2>&1 | tail -3"), { check: 'python -m pytest', ran: true, alone: false })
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

test('as a process: keeps its record between events, and stays quiet on bad input', () => {
  const file = fileURLToPath(new URL('./gate.mjs', import.meta.url))
  const env = { ...process.env, CLAUDE_PLUGIN_DATA: mkdtempSync(join(tmpdir(), 'gate-')) }
  const run = (e) => spawnSync(process.execPath, [file], { env, input: typeof e === 'string' ? e : JSON.stringify({ session_id: 's/1', ...e }), encoding: 'utf8' })
  assert.match(run({ hook_event_name: 'SessionStart' }).stdout, /A timeout does not mean nothing happened/)
  run(prompt)
  run(edit())
  assert.ok(back(JSON.parse(run(stop()).stdout)))
  const bad = run('not json')
  assert.equal(bad.status, 0)
  assert.equal(bad.stdout, '')
})
