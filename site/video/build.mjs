import fs from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn, execFileSync } from 'node:child_process';
import { once } from 'node:events';
import { createHash } from 'node:crypto';
import { chromium } from 'playwright';
import { serveStatic, closeServer } from '../shots.mjs';
import { scenes } from './scenes.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SITE = path.dirname(HERE), REPO = path.dirname(SITE);
const OUT = path.join(HERE, 'out');
const FPS = 30, EPOCH = new Date('2026-01-01T12:00:00Z');
const FFMPEG = process.env.FFMPEG || 'ffmpeg';
const FFPROBE = process.env.FFPROBE || (path.dirname(FFMPEG) === '.' ? 'ffprobe' : path.join(path.dirname(FFMPEG), 'ffprobe'));
const NAMES = ['REAPER', 'VIPER', 'NOMAD', 'GHOST', 'HAVOC', 'SABLE', 'ONYX', 'DRIFT'];
const args = process.argv.slice(2);
for (const arg of args) if (!['--only=landscape', '--only=square', '--keep-frames', '--help'].includes(arg)) {
  throw new Error(`Unknown option: ${arg}`);
}
if (args.filter(a => a.startsWith('--only=')).length > 1) throw new Error('Use only one --only option');
if (args.includes('--help')) {
  console.log('node site/video/build.mjs [--only=landscape|square] [--keep-frames]\nVIDEO_MC_PORT, VIDEO_HUD_PORT, VIDEO_PORT: optional ports (default 0).\nFFMPEG and FFPROBE: optional executable paths.');
  process.exit(0);
}
const keep = args.includes('--keep-frames');
const cuts = args.includes('--only=square') ? ['square'] : args.includes('--only=landscape') ? ['landscape'] : ['landscape', 'square'];

function port(name) {
  const value = process.env[name] ?? '0';
  if (!/^\d+$/.test(value) || +value > 65535) throw new Error(`Invalid ${name}: ${value}`);
  return +value;
}
function run(binary, argv) {
  return new Promise((resolve, reject) => {
    const proc = spawn(binary, argv, { stdio: ['ignore', 'ignore', 'pipe'] });
    let log = '';
    proc.stderr.on('data', chunk => { log = (log + chunk).slice(-12000); });
    proc.on('error', reject);
    proc.on('close', code => code === 0 ? resolve() : reject(new Error(`${binary} exited ${code}: ${log}`)));
  });
}
async function hash(file) {
  return createHash('sha256').update(await fs.readFile(file)).digest('hex');
}
async function filesUnder(root) {
  const entries = await fs.readdir(root, { withFileTypes: true });
  const groups = await Promise.all(entries.map(e => e.isDirectory() ? filesUnder(path.join(root, e.name)) : [path.join(root, e.name)]));
  return groups.flat().sort();
}
async function newPage(context, width, height) {
  const page = await context.newPage();
  await page.setViewportSize({ width, height });
  page.setDefaultTimeout(15000);
  page.captureErrors = [];
  page.on('pageerror', error => page.captureErrors.push(error.message));
  return page;
}
async function freeze(page) {
  await page.clock.install({ time: new Date(EPOCH.getTime() - 1000) });
  await page.clock.pauseAt(EPOCH);
}
async function settle(page) {
  await within(page.evaluate(() => document.fonts.ready), 'capture fonts');
  await page.clock.runFor(100);
  // App timers and CSS animations have separate timelines. Finish entrance fades
  // at their real end state. Keep intentional disabled and stale row opacity.
  await page.evaluate(() => {
    for (const animation of document.getAnimations()) {
      if (Number.isFinite(animation.effect?.getComputedTiming().endTime)) animation.finish();
    }
  });
  await page.screenshot({ type: 'jpeg', quality: 20, animations: 'disabled' });
  if (page.captureErrors.length) throw new Error(`UI error: ${page.captureErrors.join('; ')}`);
}
async function visibleNames(page, clip = null) {
  return page.evaluate(({ names, clip }) => {
    const visible = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (!node.parentElement?.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const box = range.getBoundingClientRect();
      const area = clip || { x: 0, y: 0, width: innerWidth, height: innerHeight };
      if (box.width && box.height && box.bottom > area.y && box.top < area.y + area.height && box.right > area.x && box.left < area.x + area.width) visible.push(node.textContent);
    }
    const text = visible.join(' ');
    return names.filter(n => new RegExp(`\\b${n}\\b`).test(text));
  }, { names: NAMES, clip });
}

// Both cuts use these exact DOM crops. There is no second crop in the composer.
async function regionBox(page, region) {
  const locator = page.locator(region.selector);
  await locator.nth(region.nth || 0).scrollIntoViewIfNeeded();
  return locator.evaluateAll((nodes, region) => {
    const chosen = region.take ? nodes.slice(0, region.take) : [nodes[region.nth || 0]];
    if (chosen.length !== (region.take || 1) || chosen.some(n => !n)) throw new Error('Missing crop target');
    const boxes = chosen.map(n => n.getBoundingClientRect());
    const pad = region.padding ?? 4;
    const x = Math.max(0, Math.floor(Math.min(...boxes.map(b => b.left)) - pad));
    const y = Math.max(0, Math.floor(Math.min(...boxes.map(b => b.top)) - pad));
    const right = Math.min(innerWidth, Math.ceil(Math.max(...boxes.map(b => b.right)) + pad));
    const bottom = Math.min(innerHeight, Math.ceil(Math.max(...boxes.map(b => b.bottom)) + pad));
    if (boxes.some(b => b.width <= 0 || b.height <= 0 || b.top < 0 || b.bottom > innerHeight || b.left < 0 || b.right > innerWidth)) {
      throw new Error(`Crop target is not fully on screen: ${region.selector}`);
    }
    return { x, y, width: right - x, height: bottom - y };
  }, region);
}

async function capture(browser, mcURL, hudURL, dir, script, panelColour) {
  const report = {};
  const mc = await newPage(browser, 1280, 1000);
  await freeze(mc);
  await mc.goto(`${mcURL}/?mock`, { waitUntil: 'networkidle' });
  await mc.clock.runFor(1500);
  for (const [id, tab] of [['mc-armory', null], ['mc-play', 'PLAY'], ['mc-kit', 'KIT'], ['mc-lobby', 'LOBBY']]) {
    if (tab) await mc.getByText(tab, { exact: true }).first().click();
    await mc.clock.runFor(1000);
    await settle(mc);
    const text = await mc.locator('body').innerText();
    if (text.length < 100) throw new Error(`Empty Mission Control screen: ${id}`);
    // Cover only address text and QR graphics. Do not replace UI text or state.
    const addresses = mc.locator('body *').filter({ hasText: /(?:\d{1,3}\.){3}\d{1,3}|ws:\/\// });
    const leaves = await addresses.evaluateAll(nodes => nodes.filter(n => ![...n.children].some(c => /(?:\d{1,3}\.){3}\d{1,3}|ws:\/\//.test(c.textContent))).map(n => {
      n.setAttribute('data-video-private', ''); return n.textContent;
    }));
    const scene = script.find(s => s.id === id);
    const opacity = await mc.locator('.screen').first().evaluate(el => getComputedStyle(el).opacity);
    if (Number(opacity) < 0.99) throw new Error(`MC entry fade is not settled: ${id} (${opacity})`);
    if (await mc.locator('[role="dialog"]:visible, [role="alertdialog"]:visible').count()) throw new Error(`Unexpected MC dialog: ${id}`);
    if (id === 'mc-play' && await mc.locator('[aria-label="game mode"] button').count() !== scene.regions.length) {
      throw new Error('Visible mode count differs from site facts');
    }
    const regions = [];
    for (const [index, region] of scene.regions.entries()) {
      const clip = await regionBox(mc, region);
      await settle(mc);
      const file = `${id}-${index}.jpg`;
      await mc.screenshot({ path: path.join(dir, file), clip, type: 'jpeg', quality: 95, animations: 'disabled',
        mask: [mc.locator('[data-video-private]'), mc.locator('canvas'), mc.locator('[aria-label*="QR"], img[alt*="QR"]')], maskColor: panelColour });
      regions.push({ file, clip, names: await visibleNames(mc, clip) });
    }
    report[id] = { names: [...new Set(regions.flatMap(r => r.names))], regions, screenOpacity: opacity, deviceScaleFactor: 2, concealedAddressElements: leaves.length };
    console.log(`captured ${id}`);
  }
  await mc.close();
  for (const scene of script.filter(s => s.ui === 'hud')) {
    const page = await newPage(browser, 891, 411);
    await freeze(page);
    await page.goto(`${hudURL}/?demo&stage=${scene.stage}`);
    await page.clock.runFor(scene.stage.startsWith('loadout') ? 1800 : 3200);
    await settle(page);
    const state = await page.evaluate(() => {
      const d = window.brxDemo, s = window.brx?.engine.state();
      return { stage: d?.stage, settled: d?.settled, replies: d?.replies,
        phase: s?.phase, alive: s?.alive, hp: s?.hp, armour: s?.armor,
        failed: (window.brx?.log || []).filter(l => /stage step failed|stage .*unknown/.test(l)) };
    });
    if (state.stage !== scene.stage || !state.settled || state.replies || state.failed.length) {
      throw new Error(`HUD stage did not settle: ${JSON.stringify(state)}`);
    }
    if (scene.stage === 'down' ? state.phase !== 'live' || state.alive !== false : scene.stage.startsWith('loadout') ? state.phase !== 'kitted' : scene.stage === 'armed' ? state.phase !== 'armed' : state.phase !== 'live' || state.alive !== true) {
      throw new Error(`Wrong HUD state: ${JSON.stringify(state)}`);
    }
    const text = await page.locator('body').innerText();
    if (/(?:\d{1,3}\.){3}\d{1,3}/.test(text)) throw new Error(`Address in HUD capture: ${scene.id}`);
    report[scene.id] = { ...state, names: await visibleNames(page) };
    await page.screenshot({ path: path.join(dir, `${scene.id}.jpg`), type: 'jpeg', quality: 95, animations: 'disabled' });
    await page.close();
    console.log(`captured ${scene.id}`);
  }
  if (![report['hud-hit'].hp, report['hud-live'].hp, report['hud-hit'].armour, report['hud-live'].armour].every(Number.isFinite) ||
      (report['hud-hit'].hp >= report['hud-live'].hp && report['hud-hit'].armour >= report['hud-live'].armour)) {
    throw new Error('The hit capture shows no damage');
  }
  return report;
}

// The composer loads site.css, whose @font-face rules point at /fonts/ (the deployed layout). A failed
// font fetch rejects document.fonts.load and stalled the render, so serve the site folders in that layout.
async function composerRoot(tmp) {
  const root = path.join(tmp, 'root');
  await fs.mkdir(root);
  for (const [name, target] of [['assets', 'assets'], ['fonts', 'public/fonts'], ['public', 'public'], ['photos', 'photos'], ['video', 'video']])
    await fs.symlink(path.join(SITE, target), path.join(root, name));
  return root;
}

// page.evaluate has no timeout of its own; a promise that never settles must fail the build, not hang it.
const within = (promise, what, ms = 60_000) => Promise.race([promise,
  new Promise((_, reject) => setTimeout(() => reject(new Error(`Timed out: ${what}`)), ms).unref())]);

async function encode(browser, baseURL, script, cut, tmp, runRel, captures) {
  const square = cut === 'square', width = square ? 720 : 1280, height = 720;
  const stem = `highlight-${square ? '1x1' : '16x9'}`;
  const cutDir = path.join(tmp, cut);
  await fs.mkdir(cutDir);
  const page = await newPage(browser, width, height);
  await page.goto(`${baseURL}/video/composer.html`);
  const outputs = ['mp4', 'webm'].map(ext => path.join(tmp, `${stem}.${ext}`));
  const proc = spawn(FFMPEG, ['-hide_banner', '-loglevel', 'warning', '-y', '-threads', '2',
    '-f', 'image2pipe', '-framerate', String(FPS), '-vcodec', 'mjpeg', '-i', 'pipe:0',
    '-map', '0:v:0', '-an', '-c:v', 'libx264', '-threads', '2', '-preset', 'slow', '-crf', '26',
    '-maxrate', '320k', '-bufsize', '640k', '-pix_fmt', 'yuv420p', '-r', '30', '-movflags', '+faststart', outputs[0],
    '-map', '0:v:0', '-an', '-c:v', 'libvpx-vp9', '-threads', '2', '-row-mt', '1', '-deadline', 'good', '-cpu-used', '3',
    '-b:v', '280k', '-crf', '35', '-pix_fmt', 'yuv420p', '-r', '30', outputs[1]],
  { stdio: ['pipe', 'ignore', 'pipe'] });
  let log = '', processError;
  proc.stderr.on('data', chunk => { log = (log + chunk).slice(-12000); });
  proc.stdin.on('error', error => { processError = error; });
  const done = new Promise((resolve, reject) => {
    proc.on('error', reject);
    proc.on('close', code => code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}: ${log}`)));
  });
  // Install a handler now, even if the child exits before the frame loop awaits it.
  done.catch(error => { processError = error; });
  let index = 0;
  try {
    for (const scene of script) {
      const src = scene.photo ? `/photos/${scene.photo}.jpg` : scene.ui ? `/video/out/tmp/${runRel}/${scene.id}.jpg` : null;
      const sources = captures[scene.id]?.regions?.map(r => `/video/out/tmp/${runRel}/${r.file}`) || (src ? [src] : []);
      const demo = !!captures[scene.id]?.names.length;
      await within(page.evaluate(({ scene, sources, demo, square }) => window.prepare({ ...scene, sources, demo }, square), { scene, sources, demo, square }), `prepare ${scene.id}`);
      let cached;
      const frames = scene.seconds * FPS;
      for (let f = 0; f < frames; f++, index++) {
        if (processError) throw processError;
        if (!cached || scene.photo) {
          await page.evaluate(({ p, motion }) => window.frame(p, motion), { p: f / (frames - 1), motion: !!scene.photo });
          cached = await page.screenshot({ type: 'jpeg', quality: 92 });
        }
        if (f === 0) await fs.writeFile(path.join(cutDir, `${scene.id}.jpg`), cached);
        if (keep) await fs.writeFile(path.join(cutDir, `frame-${String(index).padStart(5, '0')}.jpg`), cached);
        if (!proc.stdin.write(cached)) await within(once(proc.stdin, 'drain'), 'ffmpeg input');
      }
      console.log(`${cut}: ${scene.id} (${scene.seconds}s)`);
    }
    proc.stdin.end();
    await done;
    // The poster is the HUD hit frame: the landing page already shows the hero photo just above the video.
    const poster = path.join(tmp, `${stem}-poster.jpg`);
    for (const quality of [5, 8, 12]) {
      await run(FFMPEG, ['-hide_banner', '-loglevel', 'error', '-y', '-i', path.join(cutDir, 'hud-hit.jpg'), '-frames:v', '1', '-q:v', String(quality), poster]);
      if ((await fs.stat(poster)).size < 150_000) break;
    }
    const duration = script.reduce((n, s) => n + s.seconds, 0);
    const checks = [];
    for (const file of outputs) {
      const probe = JSON.parse(execFileSync(FFPROBE, ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file], { encoding: 'utf8' }));
      const s = probe.streams[0], bytes = (await fs.stat(file)).size;
      if (probe.streams.length !== 1 || s.codec_type !== 'video' || s.width !== width || s.height !== height ||
          s.pix_fmt !== 'yuv420p' || s.r_frame_rate !== '30/1' || Math.abs(Number(probe.format.duration) - duration) > 0.1 ||
          s.codec_name !== (file.endsWith('.mp4') ? 'h264' : 'vp9')) throw new Error(`Invalid output: ${file}`);
      if (bytes >= 5_000_000) throw new Error(`File exceeds 5 MB: ${file} (${bytes})`);
      if (bytes >= 3_000_000) console.warn(`Above 3 MB target: ${file} (${bytes})`);
      if (file.endsWith('.mp4')) {
        const data = await fs.readFile(file);
        let offset = 0, moov = -1, mdat = -1;
        while (offset + 8 <= data.length) {
          const size = data.readUInt32BE(offset), type = data.toString('ascii', offset + 4, offset + 8);
          if (type === 'moov') moov = offset;
          if (type === 'mdat') mdat = offset;
          if (size < 8) break;
          offset += size;
        }
        if (moov < 0 || mdat < 0 || moov > mdat) throw new Error('MP4 lacks faststart');
      }
      // Decode the whole stream as an independent corruption check.
      await run(FFMPEG, ['-v', 'error', '-xerror', '-i', file, '-f', 'null', '-']);
      checks.push({ file: path.basename(file), bytes, duration: Number(probe.format.duration), width, height, fps: FPS, codec: s.codec_name, audio: false });
    }
    const posterBytes = (await fs.stat(poster)).size;
    if (posterBytes >= 150_000) throw new Error(`Poster exceeds 150 KB: ${posterBytes}`);
    checks.push({ file: path.basename(poster), bytes: posterBytes });
    return { files: [...outputs, poster], checks };
  } finally {
    if (proc.exitCode === null) proc.kill('SIGTERM');
    await done.catch(() => {});
    await page.close();
  }
}

async function main() {
  const script = scenes(REPO);
  const duration = script.reduce((n, s) => n + s.seconds, 0);
  if (duration < 50 || duration > 65) throw new Error(`Duration outside the brief: ${duration}s`);
  if (script.filter(s => ['open', 'credit', 'end'].includes(s.id)).reduce((n, s) => n + s.seconds, 0) > 9) throw new Error('Closing cards exceed 9 seconds');
  const landing = (await fs.readFile(path.join(REPO, 'docs/platform/index.md'), 'utf8')).split('\n');
  const css = await fs.readFile(path.join(SITE, 'assets/site.css'), 'utf8');
  const panelColour = css.match(/:root\.landing\s*\{[^}]*--panel:\s*([^;]+);/)?.[1].trim();
  if (!panelColour) throw new Error('Missing landing page --panel colour');
  for (const scene of script) {
    if (scene.ui && (scene.seconds < 3 || scene.seconds > 4)) throw new Error(`UI hold outside 3 to 4 seconds: ${scene.id}`);
    if (!landing.some(l => l.includes(scene.anchor))) throw new Error(`Claim source gone from the landing page: ${scene.id} (${scene.anchor})`);
    if (/[\u2014]/.test(scene.caption + (scene.detail || ''))) throw new Error(`Em dash: ${scene.id}`);
    if ((scene.caption + ' ' + (scene.detail || '')).trim().split(/\s+/).length > 8) throw new Error(`Caption too long: ${scene.id}`);
  }
  for (const file of ['app/www/app.js', 'webapp/mc/dist/index.html', ...script.filter(s => s.photo).map(s => `site/photos/${s.photo}.jpg`)]) {
    if (!existsSync(path.join(REPO, file))) throw new Error(`Missing built input: ${file}`);
  }
  const encoders = execFileSync(FFMPEG, ['-hide_banner', '-encoders'], { encoding: 'utf8' });
  for (const encoder of ['libx264', 'libvpx-vp9']) if (!encoders.includes(encoder)) throw new Error(`Missing encoder: ${encoder}`);
  execFileSync(FFPROBE, ['-version'], { stdio: 'ignore' });
  await fs.mkdir(path.join(OUT, 'tmp'), { recursive: true });
  // Exclusive file prevents two builds from publishing into the same output folder.
  const lockPath = path.join(OUT, '.build.lock');
  const lock = await fs.open(lockPath, 'wx');
  let browser, tmp;
  const servers = [];
  const allowed = new Set();
  const blockRemote = ctx => ctx.route('**/*', route => allowed.has(new URL(route.request().url()).origin) ? route.continue() : route.abort());
  const inputs = async () => ['docs/platform/index.md', 'site/assets/site.css', 'site/lib/facts.mjs', 'site/shots.mjs', 'mcp/brx_mcp/mc/state.py',
    'site/video/build.mjs', 'site/video/scenes.mjs', 'site/video/composer.html',
    ...(await filesUnder(path.join(REPO, 'app/www'))).map(p => path.relative(REPO, p)),
    ...(await filesUnder(path.join(REPO, 'webapp/mc/dist'))).map(p => path.relative(REPO, p)),
    ...(await filesUnder(path.join(SITE, 'public/fonts'))).map(p => path.relative(REPO, p)),
    ...new Set(script.filter(s => s.photo).map(s => `site/photos/${s.photo}.jpg`))];
  const fingerprint = async () => Object.fromEntries(await Promise.all((await inputs()).map(async p => [p, await hash(path.join(REPO, p))])));
  try {
    const fingerprints = await fingerprint();
    tmp = await fs.mkdtemp(path.join(OUT, 'tmp', 'render-'));
    const urls = [];
    for (const [root, env, label] of [
      [path.join(REPO, 'webapp/mc/dist'), 'VIDEO_MC_PORT', 'Mission Control'],
      [path.join(REPO, 'app/www'), 'VIDEO_HUD_PORT', 'HUD'], [await composerRoot(tmp), 'VIDEO_PORT', 'composer'],
    ]) {
      const server = await serveStatic(root, port(env), label);
      servers.push(server);
      const url = `http://127.0.0.1:${server.address().port}`;
      urls.push(url); allowed.add(url);
    }
    browser = await chromium.launch();
    // Fresh contexts hold no user data. Block all non-local network requests.
    const context = await browser.newContext({ serviceWorkers: 'block', locale: 'en-GB', timezoneId: 'UTC', deviceScaleFactor: 2, colorScheme: 'dark', reducedMotion: 'reduce' });
    await blockRemote(context);
    // Seed random values so mock identifiers and jitter do not depend on the run.
    await context.addInitScript(() => {
      let seed = 731;
      Math.random = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
    });
    const captures = await capture(context, urls[0], urls[1], tmp, script, panelColour);
    // Capture at 2x, compose at 1x. ffmpeg must receive the requested output size.
    const composer = await browser.newContext({ serviceWorkers: 'block', deviceScaleFactor: 1, colorScheme: 'dark' });
    await blockRemote(composer);
    const results = [];
    for (const cut of cuts) results.push(await encode(composer, urls[2], script, cut, tmp, path.basename(tmp), captures));
    // A rebuild of app/www or webapp/mc/dist during the render would mix old and new UI in the video.
    if (JSON.stringify(await fingerprint()) !== JSON.stringify(fingerprints)) throw new Error('An input changed during the render. Run the build again.');
    const manifest = { duration, fps: FPS, cuts, scenes: script,
      captures, files: results.flatMap(r => r.checks), inputs: fingerprints, chromium: browser.version(),
      ffmpeg: execFileSync(FFMPEG, ['-version'], { encoding: 'utf8' }).split('\n')[0], frames: keep ? path.relative(OUT, tmp) : null };
    // Publish only after every requested cut passes. Prior outputs survive a failed build.
    for (const file of results.flatMap(r => r.files)) await fs.rename(file, path.join(OUT, path.basename(file)));
    await fs.writeFile(path.join(OUT, `manifest-${cuts.join('-')}.json`), JSON.stringify(manifest, null, 2) + '\n');
    // The site reads the screen-reader text from this file, so the text always matches the published video.
    // It is written last and holds the hash of each landscape file: after a part publish, the site build refuses the set.
    if (cuts.includes('landscape')) await fs.writeFile(path.join(OUT, 'highlight-16x9.json'), JSON.stringify({
      files: Object.fromEntries(await Promise.all(['highlight-16x9.mp4', 'highlight-16x9.webm', 'highlight-16x9-poster.jpg'].map(async f => [f, await hash(path.join(OUT, f))]))),
      captions: script.map(s => [s.caption, s.detail].filter(Boolean).join(' ')),
    }, null, 2) + '\n');
    console.log(JSON.stringify(manifest.files, null, 2));
    if (!keep) await fs.rm(tmp, { recursive: true });
  } catch (error) {
    if (tmp) console.error(`Build evidence retained: ${path.relative(REPO, tmp)}`);
    throw error;
  } finally {
    try { await browser?.close(); }
    finally {
      await Promise.allSettled(servers.map(closeServer));
      await lock.close();
      await fs.unlink(lockPath);
    }
  }
}

main().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
