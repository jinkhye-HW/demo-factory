// Records the demo as a short video: title card -> the story walked in Chrome with captions and a visible pointer -> end card.
// Usage: node video.mjs <spec.json> <out dir>. spec = { url, title: [big, small], steps: [{click|type|waitfor|hold, css, wait, ms, caption}], end: [big, small] }
import { chromium } from '/opt/dfbuild/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const [specFile, out] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(specFile, 'utf8'));
const W = 1280, H = 800;
fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out, { recursive: true });
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: out, size: { width: W, height: H } } });
const p = await ctx.newPage();
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// a clean two-line card: big line, small line
const card = (big, small) => p.setContent(`<body style="margin:0;height:100vh;display:grid;place-content:center;gap:14px;background:#16161a;color:#fff;font-family:system-ui,sans-serif;text-align:center">
  <div style="font-size:60px;font-weight:800;letter-spacing:-.02em">${esc(big)}</div><div style="font-size:24px;color:#E58A94;font-weight:600">${esc(small)}</div></body>`);

// caption bar + pointer live in the page; re-added after every navigation
async function overlay(text) {
  await p.evaluate(t => {
    let c = document.getElementById('__cap');
    if (!c) {
      c = Object.assign(document.createElement('div'), { id: '__cap' });
      c.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);max-width:900px;padding:10px 22px;border-radius:10px;background:rgba(0,0,0,.78);color:#fff;font:500 24px/1.35 system-ui,sans-serif;z-index:2147483647;box-shadow:0 8px 30px rgba(0,0,0,.3);pointer-events:none;text-align:center';
      const m = Object.assign(document.createElement('div'), { id: '__ptr' });
      m.style.cssText = 'position:fixed;left:640px;top:400px;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:rgba(207,59,77,.35);border:2px solid #CF3B4D;z-index:2147483647;pointer-events:none;transition:left .6s ease,top .6s ease,transform .15s';
      document.body.append(c, m);
    }
    c.innerHTML = t; c.style.display = t ? '' : 'none';
  }, text ? esc(text) : '').catch(() => {});
}
async function pointAt(el) {
  const r = await el.boundingBox(); if (!r) return;
  await p.evaluate(([x, y]) => { const m = document.getElementById('__ptr'); if (m) { m.style.left = x + 'px'; m.style.top = y + 'px'; } }, [r.x + r.width / 2, r.y + r.height / 2]);
  await p.waitForTimeout(700);
  await p.evaluate(() => { const m = document.getElementById('__ptr'); if (m) m.style.transform = 'scale(.7)'; });
}
async function find(text) {
  for (const l of [p.getByRole('button', { name: text }), p.getByRole('link', { name: text }), p.getByText(text, { exact: false })]) {
    const n = await l.count().catch(() => 0);
    for (let i = 0; i < n; i++) if (await l.nth(i).isVisible()) return l.nth(i);
  }
  return null;
}

const problems = [];
await card(...spec.title); await p.waitForTimeout(3500);
await p.goto(spec.url, { waitUntil: 'load', timeout: 30000 }); await p.waitForTimeout(1200);
for (const s of spec.steps) {
  await overlay(s.caption); await p.waitForTimeout(s.click || s.type ? 900 : 300);
  if (s.click) {
    const el = s.css ? p.locator(s.css).first() : await find(s.click);
    if (!el || !(await el.isVisible().catch(() => false))) { problems.push(`no "${s.click}"`); continue; }
    await pointAt(el);
    await el.click({ timeout: 5000 }).catch(e => problems.push(`click "${s.click}": ${e.message.split('\n')[0]}`));
    await p.waitForTimeout(Math.max(1800, s.wait ?? 0));
  } else if (s.type) {
    await p.locator(s.css).first().pressSequentially(s.type, { delay: 35 }).catch(e => problems.push(`type: ${e.message.split('\n')[0]}`));
  } else if (s.waitfor) {
    await p.getByText(s.waitfor, { exact: false }).first().waitFor({ timeout: s.ms ?? 60000 }).catch(() => problems.push(`"${s.waitfor}" never appeared`));
    await p.waitForTimeout(3200);  // let the viewer read the AI result
  } else await p.waitForTimeout(s.hold ?? 4000);
}
await overlay(null); await p.waitForTimeout(800);
await card(...spec.end); await p.waitForTimeout(4000);
const video = await p.video().path();
await ctx.close(); await b.close();
fs.renameSync(video, `${out}/raw.webm`);
console.log(JSON.stringify({ problems }));
