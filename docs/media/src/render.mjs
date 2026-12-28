// node docs/media/src/render.mjs [folder with playwright]   needs playwright and ffmpeg; writes done and twice, .gif and .mp4, to docs/media/
import { execFileSync } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const { chromium } = createRequire(join(process.argv[2] ?? process.cwd(), 'package.json'))('playwright')
const out = fileURLToPath(new URL('..', import.meta.url)), FPS = 20
const browser = await chromium.launch()
await Promise.all(['done', 'twice'].map(async (name) => {
  const frames = mkdtempSync(join(tmpdir(), `${name}-`)), page = await browser.newPage({ viewport: { width: 960, height: 540 }, deviceScaleFactor: 2 })
  await page.goto(new URL('./done.html', import.meta.url).href + `#${name}`)
  const n = Math.round(await page.evaluate(() => window.LENGTH) * FPS)
  for (let i = 0; i < n; i++) {
    await page.evaluate((t) => window.draw(t), i / FPS)
    await page.screenshot({ path: join(frames, `${String(i).padStart(4, '0')}.png`) })
  }
  const ff = (...a) => execFileSync('ffmpeg', ['-v', 'error', '-y', '-framerate', String(FPS), '-i', join(frames, '%04d.png'), ...a])
  ff('-vf', 'scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none', join(out, `${name}.gif`))
  ff('-pix_fmt', 'yuv420p', '-crf', '18', join(out, `${name}.mp4`))
}))
await browser.close()
