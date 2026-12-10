// tools/screenshots.js
// Takes screenshots of the real extension running in a real browser, for the
// poster and slides. Weekly totals shown in the popup are SAMPLE DATA set by
// this script; everything else is the extension's own behaviour.
// Run with: node tools/screenshots.js <output-folder>
const path = require("path"), fs = require("fs"), http = require("http"), os = require("os");
const { chromium } = require("playwright");
const EXT = path.join(__dirname, "..");
const OUT = path.resolve(process.argv[2] || "screenshots");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const server = http.createServer((req, res) => {
    const f = path.join(EXT, decodeURIComponent(req.url.split("?")[0]));
    if (!f.startsWith(EXT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { "Content-Type": "text/html" }); res.end(fs.readFileSync(f));
  }).listen(0);
  const base = "http://localhost:" + server.address().port;
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "sentinel-shots-")), {
    channel: "chromium", headless: true, viewport: { width: 1180, height: 760 }, deviceScaleFactor: 2,
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT],
  });
  const sw = ctx.serviceWorkers()[0] || (await ctx.waitForEvent("serviceworker"));
  const extId = new URL(sw.url()).host;
  await sleep(1500);
  for (const p of ctx.pages()) if (p.url().includes("options.html")) await p.close();
  const page = ctx.pages()[0] || (await ctx.newPage());

  // ---- sample profile and sample week (clearly labelled as sample data wherever it is shown)
  const setWeek = (minutesByDay, strikes) => sw.evaluate(async ({ minutesByDay, strikes }) => {
    const now = new Date(), wk = weekKey(now), keys = weekDayKeys(now), daily = {};
    let total = 0;
    keys.forEach((k, i) => { if (minutesByDay[i]) { daily[k] = minutesByDay[i] * 60; total += minutesByDay[i] * 60; } });
    await chrome.storage.local.set({
      weeklyExposure: { [wk]: total }, dailyExposure: daily,
      notifyState: { weekKey: wk, lastBucket: strikes, strikes, escalatedAt: strikes >= 3 ? Date.now() : null },
      profile: { userName: "Alex", confidantName: "Sam", confidantContact: "sam@example.com", confidantConsent: true },
    });
  }, { minutesByDay, strikes });
  const setSetting = (k, v) => sw.evaluate(async ({ k, v }) => {
    const { settings } = await chrome.storage.local.get(["settings"]); settings[k] = v; await chrome.storage.local.set({ settings });
  }, { k, v });

  // ---- the feed page, shown as a visitor would see it (demo control panel hidden)
  await page.goto(base + "/demo.html"); await page.bringToFront(); await sleep(1500);
  await page.evaluate(() => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[6].click());
  await page.addStyleTag({ content: "#panel-host{display:none!important} #page{margin:0 auto!important;max-width:720px!important}" });
  await sleep(2600);
  const post = page.locator("article", { hasText: "night_owl_0412" });
  await post.evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 250));
  await sleep(1500);
  await page.screenshot({ path: path.join(OUT, "page_feed_counting.png") });

  // ---- popup while counting (opened as its own tab; the live counter is fed the value it would show)
  const popup = async (file, { live, openPreview, width = 340 } = {}) => {
    const p = await ctx.newPage();
    await p.setViewportSize({ width, height: 900 });
    if (live) {
      await p.addInitScript((secs) => {
        const orig = chrome.runtime.sendMessage.bind(chrome.runtime);
        chrome.runtime.sendMessage = (m, ...rest) => (m && m.type === "GET_LIVE" ? Promise.resolve({ tracking: true, seconds: secs }) : orig(m, ...rest));
      }, live);
    }
    await p.goto(`chrome-extension://${extId}/popup.html`);
    await sleep(1400);
    if (openPreview) { await p.click("#previewBtn"); await sleep(200); }
    const h = await p.evaluate(() => document.body.scrollHeight);
    await p.setViewportSize({ width, height: h });
    await p.screenshot({ path: path.join(OUT, file) });
    await p.close(); await page.bringToFront(); await sleep(800);
  };
  await setWeek([0, 3.1, 0.6, 4.9, 2.4, 1.4, 0], 0);
  await popup("popup_counting_SAMPLE-DATA.png", { live: 42 });

  // ---- blur option on
  await setSetting("softenFlagged", true); await sleep(2500);
  await post.evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 250));
  await sleep(1200);
  await page.screenshot({ path: path.join(OUT, "page_feed_blurred.png") });
  await setSetting("softenFlagged", false); await sleep(1500);

  // ---- three strikes: reach-out panel
  await setWeek([0, 22, 18, 31, 14, 9, 0], 3);
  await popup("popup_reach_out_SAMPLE-DATA.png", {});
  await popup("popup_reach_out_preview_SAMPLE-DATA.png", { openPreview: true });

  // ---- an ordinary page: nothing flagged
  await setWeek([0, 3.1, 0.6, 4.9, 2.4, 1.4, 0], 0);
  await page.evaluate(() => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[0].click());
  await sleep(2600);
  await popup("popup_nothing_flagged_SAMPLE-DATA.png", {});

  // ---- the busy page that v0.3 missed
  await page.evaluate(() => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[5].click());
  await sleep(2600);
  await page.screenshot({ path: path.join(OUT, "page_busy_flagged.png") });

  // ---- setup page
  const opt = await ctx.newPage();
  await opt.setViewportSize({ width: 760, height: 900 });
  await opt.goto(`chrome-extension://${extId}/options.html`); await sleep(800);
  await opt.fill("#threshold", "20"); await opt.dispatchEvent("#threshold", "input");
  await opt.screenshot({ path: path.join(OUT, "setup_page_SAMPLE-DATA.png"), fullPage: true });
  await opt.close();

  // ---- the demo page with its control panel
  await page.addStyleTag({ content: "#panel-host{display:block!important} #page{margin:0 0 0 330px!important}" });
  await page.evaluate(() => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[6].click());
  await sleep(2600);
  await page.screenshot({ path: path.join(OUT, "demo_page.png") });

  await ctx.close(); server.close();
  console.log("saved to", OUT, fs.readdirSync(OUT).join(", "));
})().catch((e) => { console.error(e); process.exit(2); });
