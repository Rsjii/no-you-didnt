// node docs/media/src/render.mjs <a folder that has playwright> [names]     needs ffmpeg; writes docs/media/check.gif, done.gif and story.gif (with .mp4), logo.png, social.png
// names, such as "story social", make only those
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const { chromium } = createRequire(join(process.argv[2] ?? process.cwd(), 'package.json'))('playwright')
const here = fileURLToPath(new URL('.', import.meta.url)), out = join(here, '..'), FPS = 20
const server = createServer((q, r) => {
  try { r.setHeader('content-type', q.url.endsWith('.js') ? 'text/javascript' : 'text/html'); r.end(readFileSync(join(here, q.url.slice(1).replace(/[^\w.]/g, '')))) } catch { r.statusCode = 404; r.end() }
}).listen(0, '127.0.0.1')
const only = process.argv.slice(3), want = (name) => !only.length || only.includes(name)
const browser = await chromium.launch()
const open = async (name, width, height, scale = 1.5) => {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale })
  await page.goto(`http://127.0.0.1:${server.address().port}/${name}.html`); await page.waitForFunction(() => document.title === 'ready')
  return page
}
if (want('logo')) await (await open('logo', 512, 512)).screenshot({ path: join(out, 'logo.png'), omitBackground: true, scale: 'css' })
if (want('social')) await (await open('card', 1280, 640)).screenshot({ path: join(out, 'social.png') })
for (const [name, to] of [['check', 'check'], ['clip', 'done'], ['story', 'story'], ['demo', 'demo']].filter((x) => want(x[1]))) {
  const [w, h] = name === 'demo' ? [1280, 720] : [960, 640], frames = mkdtempSync(join(tmpdir(), 'clip-')), scale = name === 'story' ? 2 : 1.5, page = await open(name, w, h, scale), n = Math.round(await page.evaluate(() => window.LENGTH) * FPS)
  // each frame depends only on its time, so eight pages share the work
  await Promise.all([page, ...await Promise.all([1, 2, 3, 4, 5, 6, 7].map(() => open(name, w, h, scale)))].map(async (p, k) => {
    for (let i = k; i < n; i += 8) { await p.evaluate((t) => window.draw(t), i / FPS); await p.screenshot({ path: join(frames, `${String(i).padStart(4, '0')}.png`) }) }
  }))
  const ff = (...a) => execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', join(frames, '%04d.png'), ...a])
  ff('-vf', 'scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none', join(out, `${to}.gif`))
  ff('-pix_fmt', 'yuv420p', '-crf', '18', join(out, `${to}.mp4`))
}
await browser.close(); server.close()
