// node docs/media/src/render.mjs <a folder that has playwright>     needs ffmpeg; writes docs/media/done.gif, done.mp4, logo.png, numbers.png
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
const browser = await chromium.launch()
const open = async (name, width, height) => {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1.5 })
  await page.goto(`http://127.0.0.1:${server.address().port}/${name}.html`); await page.waitForFunction(() => document.title === 'ready')
  return page
}
await (await open('logo', 512, 512)).screenshot({ path: join(out, 'logo.png'), omitBackground: true, scale: 'css' })
await (await open('numbers', 1280, 640)).screenshot({ path: join(out, 'numbers.png') })
const frames = mkdtempSync(join(tmpdir(), 'clip-')), page = await open('clip', 960, 640), n = Math.round(await page.evaluate(() => window.LENGTH) * FPS)
// each frame depends only on its time, so four pages share the work
await Promise.all([page, ...await Promise.all([1, 2, 3].map(() => open('clip', 960, 640)))].map(async (p, k) => {
  for (let i = k; i < n; i += 4) { await p.evaluate((t) => window.draw(t), i / FPS); await p.screenshot({ path: join(frames, `${String(i).padStart(4, '0')}.png`) }) }
}))
await browser.close(); server.close()
const ff = (...a) => execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', join(frames, '%04d.png'), ...a])
ff('-vf', 'scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none', join(out, 'done.gif'))
ff('-pix_fmt', 'yuv420p', '-crf', '18', join(out, 'done.mp4'))
