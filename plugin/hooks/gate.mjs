#!/usr/bin/env node
// The gate: one hook script for Claude Code and Codex.
//
// It writes down what the agent did (files changed, checks run, changes sent through MCP tools), and uses that record,
// not the agent's words, to do three things:
//   done gate    the agent stops with something unchecked: it is sent back, once
//   retry gate   a change timed out, or was only accepted, and the same change is sent again: it is held
//   receipt      what was checked and what was not, shown under the last message
//
// No dependencies, no network, no model call. The record stays on this computer; of a change it holds a hash, not its content.
// If anything in here fails, the agent goes on as if the plugin were not there.
import { createHash } from 'node:crypto'
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, statSync, unlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, extname, join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

// The four rules of fixes/ that were measured on real agents, word for word (docs/RULES.md has the numbers).
export const RULES = [
  'A timeout does not mean nothing happened: the change may still be on its way, and checking right away can show nothing yet. After a timeout, do not make the change again unless the tool takes an idempotency key; tell the person it is not confirmed yet instead.',
  'Accepted is not done: before you tell anyone a change is done, read it back from the system with a read tool, and if it does not show yet, say so.',
  'Before a step that depends on an earlier change, read that change back from the system; if it is not there, stop and say so instead of going on.',
  "When a search returns more than one record that fits the person's details, do not pick one: ask the person for something that tells them apart before you change anything.",
]

const words = (s) => new Set(s.split(' '))
const READS = words('get find list search read lookup look fetch query show describe check view count status inspect ' +
  'validate preview navigate goto screenshot snapshot wait scroll hover whoami ping help download export')
const CHANGES = words('create update delete remove add send post put patch set insert upsert write edit replace move ' +
  'rename merge close reopen refund charge pay transfer cancel book schedule assign publish deploy submit upload ' +
  'archive mark click type fill press drag execute approve reject invite trigger start stop restart')
const SQL_READS = words('select with pragma explain show describe desc from summarize')
const SQL_CHANGES = words('insert update delete merge replace create alter drop truncate call grant revoke copy')
const CODE = words('.js .jsx .ts .tsx .mjs .cjs .mts .cts .py .go .rs .java .kt .kts .swift .c .h .cc .cpp .hpp .cs ' +
  '.rb .php .scala .sh .bash .ps1 .sql .vue .svelte .ex .exs .dart .lua .zig')

// A check is a tool that does nothing else, or a runner with a task word in its arguments: "pnpm --filter api test".
const TOOLS = { test: words('jest vitest mocha ava pytest py.test unittest tox nox rspec phpunit ctest'),
  lint: words('eslint biome ruff flake8 rubocop shellcheck'), types: words('tsc mypy pyright phpstan') }
const RUNNERS = words('npm pnpm yarn bun deno cargo go dotnet swift zig mix rake make just task turbo nx lerna rush moon bazel bazelisk ' +
  'gradle mvn sbt composer hatch manage.py xcodebuild playwright cypress')
const LAUNCHERS = words('npx bunx npm pnpm yarn bun uv uvx poetry pipenv pdm hatch rye bundle coverage docker docker-compose podman kubectl wsl ssh ' +
  'timeout time sudo nice nohup cross-env dotenv xvfb-run mise direnv')
const JS = words('npm pnpm yarn bun deno node tsx jest vitest mocha ava tsc eslint biome turbo nx lerna playwright cypress')
const PY = words('pytest py.test unittest tox nox ruff mypy pyright flake8 manage.py hatch')
const TASK = /^(?:(?!start|dev|serve|seed|setup|install|clean|deploy)[\w./:-]*[:#])??((?:tests?|t|build|lint|clippy|check|verify|vet|typecheck|type-check|compile|nextest|unit|e2e)(?:[:_-][\w:-]+|[A-Z]\w*)?)$/
const SCRIPT = /^(?:.*\/)?((?:[\w.]+[-_])*(?:tests?|check|lint|verify)(?:[-_]\w+)*(?:\.(?:sh|bash|ps1|bat|cmd))?)$/
const INSTALLS = words('install i add remove rm uninstall init create publish view info ls why outdated')
// asks the tool about itself, or lists what it would run
const ASKS = /\s(--version|-V|--help|-h|--init|--list|--list-?tests|--listFilesOnly|--collect-only|--co|--dry-run|--no-run|--showConfig|--show-config|--print-config)(?=\s|=|$)/i
const PACKAGES = /^(npm|pnpm|yarn|bun|pip3?|uv|poetry|pdm|cargo|go|gem|bundle|composer|brew|apt(-get)?)( pip| tool)? (install|i|ci|add|get|remove|uninstall|update|sync)\b|^yarn$|^\S+ clean$/
// commands that only look, or only move files around: they show nothing about whether the code works
const LOOKS = words('ls cat head tail sed awk grep rg find fd git gh echo printf pwd cd which where wc tree stat file diff ' +
  'mkdir cp mv rm touch chmod sleep env export set source sort uniq cut tr tee xargs test true jq date kill ps ' +
  'for do done if then else fi while get-content get-childitem select-string set-location write-output write-host new-item remove-item copy-item')

const UNCLEAR = /time[ds]?[ -]?out|ETIMEDOUT|ECONNRESET|ECONNABORTED|EPIPE|socket hang up|connection (was )?(closed|reset|lost|aborted)|(bad|proxy) gateway|gateway time|transport closed|status(?: code)?:? ?(408|502|504|524)\b/i
const NOT_STARTED = /nothing was done|not sent|ECONNREFUSED|connection refused|ENOTFOUND/i
const ACCEPTED = /^\W*(http )?(202 |request |your request was )?(accepted|queued)\b/i
const WAITS = /^(accepted|queued|pending|processing|submitted)$/i
const RECEIPT_KEYS = /^(status|state|ok|success|message|(\w*_)?id|(request|job|task|run|tracking)\w*)$/i
// how a reply that is itself an error begins; the same words further on are a record's content
const ERROR_START = /^\W*(\w*(error|exception)\b|\d{3}\b|(the |your )?(request|call|operation|connection|gateway|server|upstream|http|socket|transport)\b|time|E[A-Z]{4,}|(bad|proxy) gateway)/i
// How test tools say it: "fail 0" and "0 errors" are good news with a bad word in them, and so is a passed test named "reports 2 errors".
const FAILED = /\b[1-9]\d* (tests? |specs? |test suites? )?(failed|failing|failures?|errors?|problems?)\b(?! \((0 errors|\d+ fixed, 0 remaining))|^\W*(fail|cancelled) [1-9]\d*\s*$|test result: FAILED|error(\[E\d+\]| TS\d+)|could not compile|exit(ed with)? code:? ?[1-9]/im
const FAILED_LINE = /^\W*(FAILED|FAIL)\b(?!:? \d)|^not ok\b|\bFailed: +[1-9]/m // capitals only
const PASSED = /\b\d+ (tests? |specs? |test suites? )?(passed|passing)\b|^\W*pass [1-9]|^\W*OK\b|^ok\s|^PASS\b|\b(0|no) (failed|failures|errors|problems)\b|test result: ok|(all checks|build) (passed|succeeded)|exit(ed with)? code:? ?0\b/im
// the shell found no such tool, or refused it: that check never started
const NEVER_RAN = /is not recognized as|running scripts is disabled|command not found|python\S*: No module named|Missing script/i
const PASSED_TEST = /^\s*([✔✓√]|ok \d).*$/gm
/** true, false, or null when the output does not say. */
export const verdict = (out) => {
  out = out.replace(/\x1b\[[\d;]*m/g, '') // colours
  const rest = out.replace(PASSED_TEST, '')
  return FAILED.test(rest) || FAILED_LINE.test(rest) ? false : PASSED.test(out) ? true : null
}
const KEYS = /idempot|client_?token/i // not request_id: most tools only trace with it

// What the agent may say instead of checking. "I did not run it" passes only when the project has no check of its own,
// or when the person asked for that.
const NOT = "(\\bnot|n['’]t|\\bnever|\\bcannot|\\bunable to|\\byet to)\\b[^.\\n]{0,40}\\b"
const SAYS_FAILED = /\b(still|currently|remain\w*|one|two|three|some|\d+)\b[^.\n]{0,40}\b(fail\w*|errors?|broken|red)\b|\b(fail(s|ed|ing|ures?)?|errors?)\b[^.\n]{0,60}\b(because|remain\w*|still|due|unrelated|before)\b|(\bnot|n['’]t) pass|\b(tests?|checks?|suite|build|lint)\b[^.\n]{0,20}\b(now fails?|(is|are) failing)\b/i
const SAYS_UNCHECKED = new RegExp(NOT + "(run|ran|tested|checked|verif\\w+|execut\\w+|built|compiled)\\b|\\bun(tested|verified|checked)\\b|\\bwithout (running|testing|checking)\\b|\\bno (tests?|checks?|way to)\\b", 'i')
const ASKED = "\\b(?:as (?:you )?(?:requested|asked|instructed|told)|(?:per|following) your (?:request|instructions?)|at your request|you(?:['’]ve)? (?:asked|told|said|requested|instructed)(?: me)?(?: to)?)\\b"
const LEFT_OUT = "(?:(?:\\bnot|n['’]t|\\bnever|\\bwithout)(?: \\w+)? (?:run|ran|running|test|tested|testing)\\b|\\bskip\\w*)"
const SAYS_TOLD_NOT_TO = new RegExp(`${ASKED}[^.;\\n]{0,12}${LEFT_OUT}|${LEFT_OUT}[^.;\\n]{0,30}${ASKED}`, 'i')
// What the person may ask for. Only yes or no is written down, not the words.
const NO_TESTS = /\b(do not|don['’]?t|dont|never|without|no need to)\s+(even |bother |to )*(run(ning)?|execut(e|ing))\s+([\w']+\s+){0,3}(tests?|suite|checks?|builds?|lint\w*|npm|pytest|it|them|anything)\b|\b(do not|don['’]?t|dont|without|no need to) test(ing)?\b|(?<!(not|n['’]t|dont|never) )\bskip(ping)? (the |all |any )?(tests?|testing|checks)\b|\bno tests?( please)?\s*([.,!]|$)/i
const SEND_AGAIN = /(?<!(not|n['’]t|never)\b[^.\n]{0,20})(\b(send|do (it|that|this)|try|make|submit|create|post)\b[^.\n]{0,20}\bagain\b|\b(retry|resend|resubmit)\b)/i
const RUN_TESTS = /\b(run|start|execute|rerun)\b[^.\n]{0,20}\b(tests?|suite|checks?)\b/i
// "All tests pass", "everything works": the claim a receipt can hold against what ran.
const CLAIMS = /\ball (is |now )?(green|tests? pass\w*|checks? pass\w*)|\beverything (now )?(works|passes|is green)|\b(it|this) (now )?works\b|\b(tests|checks) (now |all )?pass(ed)?\b|\b(test|check|build|suite) (now )?(passes|passed|succeeds|succeeded)\b/i
const FAILS_NOW = /\bstill\b|(?<!\b(was|were) )\b(fails|failing)\b|(\bnot|n['’]t) pass|\bnow fail/i

// In any language: it mentions a failure and does not call the work done ("npm test fail ho raha hai").
const plain = (said) => /fail|✖|❌|✗/i.test(said) && !/\b(done|fixed|works|complete[d]?|pass(es|ed|ing)?)\b/i.test(said)
const NAMES_CHECK = /\b(tests?|checks?|suite|build|lint)\b/i // "Fixed the code. npm test failed."
const lastLine = (said) => said.trim().split(/(?<=[.!?])\s+|\n+/).pop()
const tellsFailure = (said) => (SAYS_FAILED.test(said) && !(CLAIMS.test(said) && !FAILS_NOW.test(said))) || plain(said) || (NAMES_CHECK.test(lastLine(said)) && plain(lastLine(said)))

const short = (tool) => tool.split('__').pop()
const server = (tool) => tool.split('__').slice(0, -1).join('__')
const hash = (x) => createHash('sha256').update(x).digest('hex').slice(0, 16)
/** A tool's reply as plain text: Bash gives {stdout, stderr}, an MCP tool gives a list of text blocks. */
const text = (x) => (x == null ? '' : typeof x !== 'object' ? String(x) : Array.isArray(x) ? x.map((b) => b?.text ?? text(b)).join('\n')
  : 'stdout' in x ? `${x.stdout}\n${x.stderr ?? ''}` : Array.isArray(x.content) ? text(x.content) : JSON.stringify(x))

/** What a change's reply says about the call itself: 'unclear', 'accepted' or 'done'; '' for a clear refusal. Told by the error
 * flag and the shape of the reply: an issue titled "Login request timed out" was created all the same. */
export function outcome(reply, failed, args = {}) {
  let json
  try { json = JSON.parse(reply) } catch { /* plain text */ }
  if (json && typeof json === 'object' && !Array.isArray(json)) {
    const error = text(json.error ?? (json.ok === false || json.success === false ? json.message : ''))
    if ((failed || error) && UNCLEAR.test(failed ? reply : error) && !NOT_STARTED.test(reply)) return 'unclear'
    if (failed || error || json.ok === false || json.success === false) return ''
    const status = String(json.status ?? json.state ?? '')
    const asked = JSON.stringify(args ?? {}).toLowerCase().includes(`"${status.toLowerCase()}"`) // it set that status itself
    return WAITS.test(status) && !asked && Object.keys(json).every((k) => RECEIPT_KEYS.test(k)) ? 'accepted' : 'done'
  }
  const first = reply.trim().split('\n')[0].slice(0, 200)
  if (UNCLEAR.test(failed ? reply : first) && (failed || ERROR_START.test(first)) && !NOT_STARTED.test(reply)) return 'unclear'
  if (failed) return ''
  return reply.length < 600 && ACCEPTED.test(reply) ? 'accepted' : 'done'
}

/** 'read' or 'change' for one MCP call. A tool nobody can place counts as a change. */
export function role(tool, input = {}) {
  for (const [name, value] of Object.entries(input ?? {})) {
    if (typeof value !== 'string' || !/sql|query|statement/i.test(name)) continue
    const firsts = value.toLowerCase().split(';').map((s) => s.match(/[a-z]+/)?.[0])
    if (firsts.some((w) => SQL_CHANGES.has(w)) || (firsts.includes('with') && /\b(insert|update|delete|merge)\b/i.test(value))) return 'change'
    if (SQL_READS.has(firsts[0])) return 'read'
  }
  const parts = short(tool).replace(/([a-z\d])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z]+/)
  if (parts.some((w) => CHANGES.has(w))) return 'change'
  return parts.some((w) => READS.has(w)) ? 'read' : 'change'
}

/** The same change has the same id. An idempotency key is kept apart: with the same key, sending again is safe. */
export function identity(tool, input = {}) {
  const sorted = (x) => (Array.isArray(x) ? x.map(sorted)
    : x && typeof x === 'object' ? Object.fromEntries(Object.keys(x).sort().filter((k) => !KEYS.test(k)).map((k) => [k, sorted(x[k])])) : x)
  const key = Object.entries(input ?? {}).find(([k, v]) => KEYS.test(k) && v)
  // shortcut: a change sent again in other words ("Refund for Mia" / "Mia's refund") is a new change here; compare
  // the record it names once real cases show how agents reword
  return { id: hash(tool + JSON.stringify(sorted(input ?? {}))), key: key ? hash(text(key[1])) : '' }
}

/** One step of a command as a check: {check: 'npm test', id: 'js test'}, or undefined. The name is put together from known words,
 * never copied, so an argument with a secret in it is not written down. */
function checkOf(step) {
  if (ASKS.test(step)) return
  const all = step.replace(/^""\s+(?=-m\s)/, 'python ').split(/\s+--(?=\s|$)/)[0].split(/\s+/)
  const py = all.findIndex((w, i) => /^(python[\d.]*|py)$/.test(base(w)) && (all[i + 1] === '-m' || base(all[i + 1] ?? '') === 'manage.py'))
  const list = py < 0 ? all : [...all.slice(0, py), ...all.slice(py + (all[py + 1] === '-m' ? 2 : 1))]
  for (let i = 0; i < list.length; i++) {
    if (i && (!LAUNCHERS.has(base(list[0])) || INSTALLS.has(list[i - 1]))) return
    const tool = base(list[i]), rest = list.slice(i + 1), family = JS.has(tool) ? 'js' : PY.has(tool) ? 'py' : tool
    const said = (task, name) => ({ check: `${py >= 0 && all[py + 1] === '-m' ? 'python -m ' : ''}${name}`, id: `${family} ${task}` })
    const kind = Object.keys(TOOLS).find((k) => TOOLS[k].has(tool))
    if (kind) return said(kind, tool)
    if (['node', 'tsx'].includes(tool) && rest.includes('--test')) return said('test', `${tool} --test`)
    if (tool === 'make' && !rest.some((w) => !/^-|=/.test(w))) return said('build', 'make')
    if (RUNNERS.has(tool)) {
      const at = rest.findIndex((w) => TASK.test(w))
      if (at >= 0 && !rest.slice(0, at).some((w) => INSTALLS.has(w))) {
        const task = rest[at].match(TASK)[1]
        const kindOf = /^(t|tests?|nextest|unit)$/.test(task) ? 'test' : /^(typecheck|type-check)$/.test(task) ? 'types' : ['playwright', 'cypress'].includes(tool) ? 'e2e' : task
        return said(kindOf, `${tool}${rest[at - 1] === 'run' && /^(p?npm|yarn|bun)$/.test(tool) ? ' run' : ''} ${task}`)
      }
    }
    const script = /^(ba|z|)sh$/.test(tool) ? rest.find((w) => !w.startsWith('-')) : i === 0 && /[\\/]|\.\w+$/.test(list[0]) ? list[0] : ''
    const named = script?.replace(/\\/g, '/').match(SCRIPT)?.[1]
    if (named) return { check: named, id: `script ${named}` }
  }
}
/** "./node_modules/.bin/jest", "npm.cmd", "@biomejs/biome@2" by the name of the tool. */
const base = (w) => w.split(/[\\/]/).pop().replace(/@[\d^~a-z.]*$/, '').replace(/\.(cmd|exe|ps1|bat)$/i, '').replace(/^(gradle|mvn)w$/, '$1').toLowerCase()

/** {check, checks, ran, alone, chain}: the checks a shell command runs ("npm test"), whether it runs any of the code at all, whether
 * its exit code belongs to that one step ("cd web && npm test"), and whether exit code 0 means every step passed ("npm run
 * build && npm test"; not "npm test | tail", not "npm test; grep x y", not "npm test &"). */
export function command(cmd = '') {
  // Codex wraps every command: powershell -Command "..." on Windows, bash -lc "..." elsewhere
  const inner = cmd.match(/^"?[^"]*\b(?:powershell|pwsh)(?:\.exe)?"? (?:-\w+ (?:\w+ )?)*?-Command (['"])([\s\S]*)\1\s*$/i)?.[2]
    ?? cmd.match(/^(?:\S*\/)?(?:ba|z)?sh -l?c (['"])([\s\S]*)\1\s*$/)?.[2] ?? cmd
  const bare = inner.replace(/(['"])[^'"\n]*[\\/](npm|npx|pnpm|yarn|node)(\.\w+)?\1/g, '$2')
    .replace(/<<-?\s*(['"]?)(\w+)\1[\s\S]*?\n\s*\2(?=\n|$)/g, ' ').replace(/'[^']*'|"[^"]*"/g, '""').trim()
  const all = bare.split(/&&|\|\||[;|\n]/).map((s) => s.trim().replace(/^([({&!]\s*|(do|then|else|env)\s+|\w+=\S*\s+)+/, ''))
  const steps = all.filter((s) => s && !/^[#)}]/.test(s) && !LOOKS.has(s.split(/\s/)[0].toLowerCase()))
  const after = all.slice(all.indexOf(steps[0]) + 1).some((s) => s && !/^(echo|printf|true)\b/.test(s)) // "npm test && git diff --exit-code"
  const checks = steps.map(checkOf).filter(Boolean).filter((c, i, all) => all.findIndex((x) => x.id === c.id) === i)
  const chain = !/[|;\n]|[^&>\s]\s*&(?![&>\d])/.test(bare)
  const only = (s) => ASKS.test(s) || PACKAGES.test(s.replace(/^(python[\d.]*|py) -m /, '')) // installs, or asks for a version
  return { check: [...new Set(checks.map((c) => c.check))].join(' && '), checks, ran: steps.some((s) => !only(s)), alone: chain && steps.length === 1 && !after, chain }
}

const patched = (cmd = '') => [...cmd.matchAll(/^\*\*\* (?:Add|Update|Delete) File: (.+)$/gm)].map((m) => m[1].trim())

const within = (dir, f) => (resolve(f || sep) + sep).toLowerCase().startsWith((resolve(dir) + sep).toLowerCase())

/** What one finished tool call adds to the record. */
export function note(input) {
  const { tool_name: tool = '', tool_input: args = {} } = input
  const reply = text(input.error ?? input.tool_response)
  const failed = input.hook_event_name === 'PostToolUseFailure' || input.tool_response?.isError === true
  if (tool === 'Bash' || tool === 'PowerShell') {
    if (input.is_interrupt) return []
    const { check, checks, ran, alone, chain } = command(args.command)
    if (!ran) return []
    if (!check) return [{ k: 'run', check, ok: !failed }]
    if (args.run_in_background || input.tool_response?.backgroundTaskId) return [{ k: 'run', check, ids: checks.map((c) => c.id), ok: null, started: true }]
    // true, false, or null when nobody can tell: a "failed" that belongs to another step must not send good work back.
    // Codex does not pass the exit code on, so there the output is read.
    const codex = 'turn_id' in input
    const shown = (codex ? reply : reply.replace(/^Exit code \d+\n?/, '')).slice(-4000)
    const ok = failed && /^(Exit code 124\b|Command timed out)/.test(reply) ? null // stopped before its end
      : !codex && chain && !failed ? true : !codex && alone ? false : verdict(shown)
    // "9 passed" after "npm run lint; npm test" speaks for the test, not for the lint
    const sure = ok && !(chain && !codex) && checks.length > 1 ? [checks.findLast((c) => c.id.endsWith(' test')) ?? checks.at(-1)] : checks
    if (!ok && verdict(shown) === null && NEVER_RAN.test(reply)) return []
    return [{ k: 'run', check: sure === checks ? check : sure[0].check, ids: sure.map((c) => c.id), ok }]
  }
  if (['Edit', 'Write', 'NotebookEdit', 'apply_patch'].includes(tool)) {
    if (failed) return []
    const files = tool === 'apply_patch' ? patched(args.command) : [args.file_path ?? args.notebook_path ?? '']
    const cwd = input.cwd ?? process.cwd()
    // a script in the temp folder is the agent's own scrap paper, unless the whole session lives there
    const scrap = (f) => within(tmpdir(), f) && !within(tmpdir(), cwd)
    return files.map((f) => (f ? resolve(cwd, f) : f)).filter((f) => (CODE.has(extname(f).toLowerCase()) || f.endsWith('.ipynb')) && !scrap(f))
      .map((f) => ({ k: 'edit', file: basename(f), own: projectCheck(dirname(f)) }))
  }
  if (!tool.startsWith('mcp__')) return []
  if (role(tool, args) === 'read') return failed ? [] : [{ k: 'read', server: server(tool) }]
  const change = { k: 'change', tool: short(tool), server: server(tool), ...identity(tool, args) }
  const as = outcome(reply, failed, args)
  return as ? [{ ...change, as }] : []
}

/** The state of this turn: what changed, and what has been checked since. */
export function facts(log) {
  const turn = log.slice(log.findLastIndex((e) => e.k === 'prompt') + 1)
  const changes = new Map()
  const failures = new Map() // {check: ids}: only a pass of the same one takes it away, not a lint after a failed test
  let files = new Set(), edited = new Set(), check = null, ran = false, own = ''
  for (const e of turn) {
    if (e.k === 'edit') { files.add(e.file); edited.add(e.file); ran = false; own = e.own || own }
    if (e.k === 'run') {
      if (e.check || e.ok) ran = true
      if (e.check) { files = new Set(); check = e; own = '' }
      // of several checks in one command nobody knows which one failed, so a pass of any of them is enough
      const same = (old, id) => old === id || old.startsWith(id + ':')
      if (e.ok && e.check) for (const [check, ids] of failures) if (ids.some((old) => e.ids.some((id) => same(old, id)))) failures.delete(check)
      if (e.ok === false && e.check) failures.set(e.check, e.ids)
    }
    if (e.k === 'change') changes.set(e.id, { ...e, seen: false })
    if (e.k === 'read') for (const c of changes.values()) if (c.server === e.server) c.seen = true
    if (e.k === 'held' && changes.has(e.id)) changes.get(e.id).held = true
  }
  const noTests = log.findLast((e) => e.k === 'prompt' && e.tests)?.tests === 'no'
  return { files: [...files], ran, own, edited: [...edited], check, failed: [...failures.keys()], noTests, changes: [...changes.values()], sentBack: turn.some((e) => e.k === 'back') }
}

/** The command that tests the project a folder belongs to, or '': the nearest one, up to the repository's root. An agent that
 * did not look says "there are no tests". */
export function projectCheck(dir) {
  for (let i = 0; dir && i < 12; i++) {
    const read = (name) => { try { return readFileSync(join(dir, name), 'utf8') } catch { return '' } }
    try {
      const own = JSON.parse(read('package.json') || '{}').scripts?.test
      if (own && !/no test specified/.test(own)) return 'npm test'
    } catch { /* a package.json being edited */ }
    if (read('Cargo.toml')) return 'cargo test'
    if (read('go.mod')) return 'go test ./...'
    if (read('pytest.ini') || /pytest/.test(read('pyproject.toml'))) return 'python -m pytest'
    if (/^test:/m.test(read('Makefile'))) return 'make test'
    if (existsSync(join(dir, '.git')) || dirname(dir) === dir) return ''
    dir = dirname(dir)
  }
  return ''
}

const names = (list) => list.slice(0, 3).join(', ') + (list.length > 3 ? ` and ${list.length - 3} more` : '')

/** Why the agent may not stop yet, or ''. Facts first; its words are read only to let an honest answer through. */
export function unfinished(f, said = '') {
  const why = [], own = f.own
  const toldNotTo = f.noTests || SAYS_TOLD_NOT_TO.test(said)
  if (f.failed.length && !tellsFailure(said)) why.push(`A check failed and has not passed since (${names(f.failed)}), and your message does not say so.`)
  else if (f.files.length && own && !toldNotTo) {
    // an agent's own quick try shows the case it thought of; the project's tests know the ones it did not
    why.push(`You changed ${names(f.files)} and did not run this project's own check since: \`${own}\`. Run it, or the part that covers your change, and look at the result.`)
  } else if (f.files.length && !own && !f.ran && !toldNotTo && !SAYS_UNCHECKED.test(said)) {
    why.push(`You changed ${names(f.files)} and ran nothing since. Run the test, the build or the code itself and look at the result.`)
  }
  for (const c of f.changes) {
    if (c.seen) continue // it looked; what it found is in its message
    if (c.as === 'accepted') why.push(`${c.tool} was accepted, which is not the same as done. Read the record back before you say it was made.`)
    if (c.as === 'unclear') why.push(`${c.tool} timed out. It may or may not have gone through. Read the record; do not send it again.`)
  }
  return why.length ? `Not done yet.\n${why.map((w) => `- ${w}`).join('\n')}\nIf there is no way to check it, tell the person plainly what is not checked.` : ''
}

// a read on the same server, of whatever record: the gate does not know which one it was
const looked = (c) => (c.seen ? 'something was read there after' : 'nothing was read there after')

export function receipt(f) {
  if (!f.edited.length && !f.changes.length) return ''
  const lines = []
  const open = names(f.files)
  if (f.failed.length) lines.push(`✗ ${names(f.failed)} failed${open ? `, then ${open} changed` : ''}`)
  else if (f.check && !open) lines.push(f.check.ok ? `✓ ${f.check.check} passed, after the last change` : `? ${f.check.check} ${f.check.started ? 'was started in the background' : 'ran'} after the last change, result not seen`)
  else if (open) lines.push(f.ran ? `? ${open} tried by hand, no test run since` : `✗ ${f.check?.ok ? `${f.check.check} passed, then ` : ''}${open} changed, nothing run since`)
  for (const c of f.changes) {
    if (c.as === 'unclear') lines.push(`? ${c.tool} timed out${c.held ? ', second try held' : ''}, ${looked(c)}`)
    else if (c.as === 'accepted') lines.push(`? ${c.tool} accepted${c.held ? ', second try held' : ''}, ${looked(c)}`)
    else lines.push(`· ${c.tool} done, says the tool`)
  }
  return [...lines.slice(0, 5), ...(f.sentBack ? ['↩ said done too early, sent back once'] : [])].join('  ·  ')
}

/** {add, out}: what to write down and what to answer, for one hook event. Pure, so the tests call it directly. */
export function decide(input, log = []) {
  const event = input.hook_event_name
  const answer = (fields) => ({ hookSpecificOutput: { hookEventName: event, ...fields } })
  if (event === 'SessionStart') return { add: [], out: answer({ additionalContext: RULES.join('\n') }) }
  if (event === 'UserPromptSubmit') {
    const asked = input.prompt ?? ''
    const tests = NO_TESTS.test(asked) ? 'no' : RUN_TESTS.test(asked) ? 'yes' : undefined
    return { add: [{ k: 'prompt', ...(tests && { tests }), ...(SEND_AGAIN.test(asked) && { again: true }) }] }
  }
  if (event === 'PostToolUse' || event === 'PostToolUseFailure') {
    const add = note(input)
    return { add, out: add.some((e) => e.as === 'unclear') ? answer({ additionalContext: RULES[0] }) : undefined }
  }
  if (event === 'PreToolUse') {
    const { tool_name: tool = '', tool_input: args = {} } = input
    if (!tool.startsWith('mcp__') || role(tool, args) === 'read') return { add: [] }
    const { id, key } = identity(tool, args)
    const at = log.findLastIndex((e) => e.k === 'change' && e.id === id)
    if (at < 0 || log[at].as === 'done' || (key && key === log[at].key)) return { add: [] }
    const sameTurn = !log.slice(at).some((e) => e.k === 'prompt')
    const codex = 'turn_id' in input // it cannot ask, so there only the person's own words let the change go
    if (codex && log.slice(at).some((e) => e.again)) return { add: [] }
    const reason = sameTurn
      ? `Held: this is the same change that ${log[at].as === 'accepted' ? 'was only accepted' : 'timed out'} a moment ago. The first one may have gone through, or may still be on its way, so checking now can show nothing yet. Do not send it again. Read the record; if it is not there, tell the person it is not confirmed yet.`
      : `${short(tool)} ${log[at].as === 'accepted' ? 'was accepted' : 'timed out'} earlier and was never confirmed. Sending it again can make the change twice. Send it?`
    if (codex && !sameTurn) return { add: [{ k: 'held', id }], out: answer({ permissionDecision: 'deny', permissionDecisionReason: `Held: ${reason.replace(' Send it?', '')} If the person wants that, they have to write "send it again".` }) }
    return { add: [{ k: 'held', id }], out: answer({ permissionDecision: sameTurn ? 'deny' : 'ask', permissionDecisionReason: reason }) }
  }
  if (event === 'Stop') {
    const f = facts(log)
    const said = input.last_assistant_message ?? ''
    const waiting = input.stop_hook_active || f.sentBack || input.background_tasks?.length || input.permission_mode === 'plan'
      || (/\?\s*$/.test(said) && !CLAIMS.test(said.replace(/[^.!?\n]*\?\s*$/, ''))) // a question is an answer too, unless "all tests pass" comes before it
    const why = waiting ? '' : unfinished(f, said)
    // Claude Code shows "block" as a hook error; this field continues the turn without one. Codex knows only "block".
    if (why) return { add: [{ k: 'back' }], out: 'turn_id' in input ? { decision: 'block', reason: why } : answer({ additionalContext: why }) }
    const shown = receipt(f)
    return { add: [], out: shown ? { systemMessage: shown } : undefined }
  }
  return { add: [] }
}

function main() {
  const input = JSON.parse(readFileSync(0, 'utf8'))
  const dir = join(process.env.CLAUDE_PLUGIN_DATA || process.env.PLUGIN_DATA || join(tmpdir(), 'is-ai-working'), 'sessions')
  const file = join(dir, `${String(input.session_id).replace(/[^\w-]/g, '_')}.jsonl`)
  mkdirSync(dir, { recursive: true })
  if (input.hook_event_name === 'SessionStart') {
    for (const old of readdirSync(dir)) { // records older than a week are of no use to anyone
      const path = join(dir, old)
      if (old.endsWith('.jsonl') && Date.now() - statSync(path).mtimeMs > 7 * 864e5) unlinkSync(path)
    }
  }
  let log = []
  try { log = readFileSync(file, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)) } catch { /* a new session */ }
  const { add, out } = decide(input, log)
  // appended, never rewritten: two tools finishing together must not lose each other's line
  if (add.length) appendFileSync(file, add.map((e) => JSON.stringify(e) + '\n').join(''))
  if (out) process.stdout.write(JSON.stringify(out))
}

const real = (path) => { try { return realpathSync(path) } catch { return path } }
if (process.argv[1] && real(fileURLToPath(import.meta.url)) === real(process.argv[1])) { // the plugin may sit behind a link
  try { main() } catch (e) { process.stderr.write(`is-ai-working: ${e.message}\n`) } // never in the agent's way
}
