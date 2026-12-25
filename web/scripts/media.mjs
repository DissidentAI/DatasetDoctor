/**
 * Rebuild every image and the demo video of the README from the running app.
 * Everything shown is a real, live audit. Nothing is mocked.
 *
 *   datasetdoctor serve            # in one terminal, with DD_WARM=1
 *   node scripts/media.mjs shots   # screenshots, banner, og.png
 *   node scripts/media.mjs video   # demo.mp4 and demo.gif (needs ffmpeg)
 *
 * Uses the installed Chrome. Set CHROME_PATH to use another Chromium.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const APP = process.env.APP_URL ?? "http://127.0.0.1:7860/";
const MEDIA = fileURLToPath(new URL("../../docs/media/", import.meta.url));
const PUBLIC = fileURLToPath(new URL("../public/", import.meta.url));
const OHLCV = "DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA";
const ADULT = "scikit-learn/adult-census-income";
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const launch = process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" };

async function shots(browser) {
  const shot = async (name, path, { width = 1440, height = 900, act, scale = 2, dir = MEDIA } = {}) => {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale });
    await page.goto(APP + path);
    if (path) await page.waitForSelector(".report");
    if (path) await page.waitForFunction(() => { const i = document.querySelector(".share img"); return !i || (i.complete && i.naturalWidth); }).catch(() => undefined);
    await wait(1200);
    await act?.(page);
    await wait(500);
    await page.screenshot({ path: join(dir, `${name}.png`) });
    await page.close();
    console.log(name);
  };
  const banner = (tag) => async (page) => page.evaluate((text) => {
    const core = document.querySelector(".example .core").outerHTML, mark = document.querySelector(".mark").outerHTML;
    document.getElementById("root").innerHTML = `<div style="height:100vh;display:flex;flex-direction:column;justify-content:center;padding:0 80px">
      <div style="display:flex;align-items:center;gap:18px;font-size:34px;font-weight:650;font-stretch:112%"><span style="width:46px;height:46px;display:grid">${mark}</span>DatasetDoctor</div>
      <div style="margin:26px 0 34px;font-size:78px;font-weight:700;font-stretch:118%;line-height:1;letter-spacing:-.03em">Check your dataset<br>before you train.</div>
      ${core}<div style="margin-top:20px;font-size:23px;color:var(--muted)">${text}</div></div>`;
    document.querySelector(".mark").style.cssText = "width:46px;height:46px";
    document.querySelector(".core-bar").style.height = "56px";
  }, tag);
  const tag = `${(demo.size.rows / 1e9).toFixed(2)} billion rows, ${demo.coverage.sampled_rows.toLocaleString("en-US")} of them read. The rest is marked as not read.`;
  await Promise.all([
    shot("landing", ""),
    shot("report", `?dataset=${OHLCV}`, { height: 1000 }),
    shot("columns", `?dataset=${ADULT}`, { height: 860, act: (p) => p.locator(".columns").evaluate((e) => e.scrollIntoView()) }),
    shot("mobile", `?dataset=${ADULT}`, { width: 390, height: 844 }),
    shot("banner", "", { width: 1280, height: 480, act: banner(tag) }),
    shot("og", "", { width: 1200, height: 630, dir: PUBLIC, scale: 1, act: banner(tag) }),
  ]);
}

async function video(browser) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  // The example is cached for the landing page: ask for a fresh audit so the scan on screen is live.
  await page.route(/audit\/stream/, (r) => r.continue({ url: `${r.request().url()}&refresh=true` }));
  await page.goto(APP);
  await page.evaluate(() => {
    const cursor = document.createElement("div");
    cursor.id = "demo-cursor";
    cursor.innerHTML = '<svg width="24" height="28" viewBox="0 0 24 28"><path d="M3 2v20l5.400-4.600 3.200 7.400 3.600-1.500-3.200-7.300H19z" fill="#fff" stroke="#08122c" stroke-width="1.600"/></svg>';
    cursor.style.cssText = "position:fixed;left:0;top:0;z-index:99;pointer-events:none;transform:translate(1000px,560px);transition:transform 650ms cubic-bezier(.4,0,.2,1)";
    document.body.append(cursor);
  });
  const move = async (locator, dx = 0.5, dy = 0.5) => {
    const b = await locator.boundingBox();
    const x = b.x + b.width * dx, y = b.y + b.height * dy;
    await page.evaluate(([a, c]) => { document.getElementById("demo-cursor").style.transform = `translate(${a}px,${c}px)`; }, [x, y]);
    await wait(680);
    await page.mouse.move(x, y);
  };
  const scrollTo = (selector, offset = 24) => page.evaluate(([s, o]) => {
    const from = scrollY, to = s ? document.querySelector(s).getBoundingClientRect().top + scrollY - o : 0, start = performance.now();
    return new Promise((done) => requestAnimationFrame(function step(now) {
      const t = Math.min(1, (now - start) / 900), e = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
      window.scrollTo(0, from + (to - from) * e);
      t < 1 ? requestAnimationFrame(step) : done();
    }));
  }, [selector, offset]);

  const dir = mkdtempSync(join(tmpdir(), "dd-demo-")), frames = [];
  const cdp = await page.context().newCDPSession(page);
  cdp.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
    const file = `${String(frames.length).padStart(5, "0")}.jpg`;
    writeFileSync(join(dir, file), Buffer.from(data, "base64"));
    frames.push({ file, at: metadata.timestamp });
    cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => undefined);
  });
  await wait(900);
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1920, maxHeight: 1080 });
  const started = Date.now();
  await wait(1100);
  const field = page.getByLabel("Hugging Face dataset");
  await move(field, 0.4);
  await field.click();
  await field.pressSequentially(OHLCV, { delay: 24 });
  await wait(250);
  await move(page.getByRole("button", { name: "Check dataset" }));
  await page.mouse.down(); await page.mouse.up();
  await page.waitForSelector(".report", { timeout: 40000 });
  await wait(1900);
  await scrollTo(".report-body");
  await wait(1700);
  await scrollTo(".columns");
  await wait(300);
  await move(page.locator(".bin").last(), 0.5, 0.7);
  await wait(900);
  await move(page.getByRole("button", { name: "timestamp", exact: true }), 0.3);
  await page.mouse.down(); await page.mouse.up();
  await wait(1100);
  await scrollTo(null);
  await wait(1300);
  const seconds = (Date.now() - started) / 1000;
  await cdp.send("Page.stopScreencast");
  await wait(200);
  if (seconds > 20) throw new Error(`${seconds.toFixed(1)} s: the live audit was throttled. Try again in a few minutes.`);

  const list = frames.map((f, i) => `file '${f.file}'\nduration ${Math.max(0.001, (frames[i + 1]?.at ?? f.at + 0.4) - f.at).toFixed(4)}`).join("\n");
  writeFileSync(join(dir, "list.txt"), `${list}\nfile '${frames.at(-1).file}'\n`);
  const ff = (...args) => execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...args], { cwd: dir, stdio: "inherit" });
  ff("-f", "concat", "-i", "list.txt", "-vf", "fps=30,scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-movflags", "+faststart", "-an", join(MEDIA, "demo.mp4"));
  ff("-i", join(MEDIA, "demo.mp4"), "-vf", "fps=12,scale=880:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", join(MEDIA, "demo.gif"));
  rmSync(dir, { recursive: true });
  console.log(`video: ${frames.length} frames in ${seconds.toFixed(1)} s`);
}

/** Refuse to illustrate the README with a throttled audit, and never write a figure by hand. */
async function completeExample() {
  for (let i = 0; i < 60; i++) {
    const list = await (await fetch(`${APP}api/examples`)).json();
    if (list.every((e) => e.summary?.coverage.windows.length === 10 && e.summary.coverage.windows.every((w) => w.state === "ok"))) return list[0].summary;
    await wait(1000);
  }
  throw new Error("The example audits are incomplete. Hugging Face may be limiting requests: try again later.");
}

mkdirSync(MEDIA, { recursive: true });
const demo = await completeExample();
const browser = await chromium.launch({ ...launch, headless: true });
try {
  await ({ shots, video }[process.argv[2]] ?? (() => { throw new Error("usage: media.mjs shots|video"); }))(browser);
} finally {
  await browser.close();
}
