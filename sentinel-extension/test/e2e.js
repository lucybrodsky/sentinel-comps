// test/e2e.js
// End-to-end tests: loads the real extension into a real browser (headless
// Chromium via Playwright), opens the demo page, and checks what Sentinel
// actually does. Includes KNOWN-ANSWER TIMING TESTS: a script keeps flagged
// content on screen for an exact number of seconds and checks that Sentinel
// counted that much, and nothing while it was off screen, blurred, or in a
// background tab.
//
// Run with:  node test/e2e.js        (needs: npm i playwright)
const path = require("path"), fs = require("fs"), http = require("http"), os = require("os");
const { chromium } = require("playwright");
const EXT = path.join(__dirname, "..");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail || "" });
  console.log((ok ? "PASS  " : "FAIL  ") + name + (detail ? "   [" + detail + "]" : ""));
}

(async () => {
  // A tiny local web server for the demo page (content scripts run on localhost).
  const server = http.createServer((req, res) => {
    const f = path.join(EXT, decodeURIComponent(req.url.split("?")[0]));
    if (!f.startsWith(EXT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { "Content-Type": f.endsWith(".html") ? "text/html" : "text/plain" });
    res.end(fs.readFileSync(f));
  }).listen(0);
  const base = "http://localhost:" + server.address().port;
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "sentinel-e2e-"));
  const ctx = await chromium.launchPersistentContext(profileDir, {
    channel: "chromium", headless: true, viewport: { width: 1200, height: 800 },
    args: ["--disable-extensions-except=" + EXT, "--load-extension=" + EXT],
  });
  let sw = ctx.serviceWorkers()[0] || (await ctx.waitForEvent("serviceworker"));
  await sleep(1500);
  for (const p of ctx.pages()) if (p.url().includes("options.html")) await p.close();   // first-run setup tab
  const page = ctx.pages()[0] || (await ctx.newPage());

  const store = () => sw.evaluate(() => chrome.storage.local.get(null));
  const active = () => sw.evaluate(async () => (await chrome.storage.session.get("sentinel")).sentinel);
  const weekSeconds = async () => {
    // banked seconds + the stretch being timed right now
    return sw.evaluate(async () => {
      const s = await chrome.storage.local.get(["weeklyExposure"]);
      const st = (await chrome.storage.session.get("sentinel")).sentinel || {};
      const banked = Object.values(s.weeklyExposure || {}).reduce((a, b) => a + b, 0);
      return banked + (st.active ? (Date.now() - st.active.start) / 1000 : 0);
    });
  };
  const scenario = async (n) => {
    await page.evaluate((n) => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[n - 1].click(), n);
    await page.evaluate(() => window.scrollTo(0, 0));
    await sleep(2600);     // content script waits 1.5 s after the page changes, then asks the background script
  };
  const pill = () => page.evaluate(() => {
    const h = document.querySelector("[data-sentinel-indicator]");
    return h ? h.shadowRoot.getElementById("msg").textContent : null;
  });
  const flaggedPost = () => page.locator("article", { hasText: "night_owl_0412" });

  await page.goto(base + "/demo.html");
  await page.bringToFront();
  await sleep(2500);

  // ---- 1. what gets flagged
  let s = await store();
  check("everyday page is not flagged", s.lastResult && s.lastResult.flagged === false, "score " + (s.lastResult && s.lastResult.score));
  await scenario(2); s = await store();
  check("research-listed term is flagged by the keyword list", s.lastResult.flagged && s.lastResult.matchedTerms.includes("thinspo"));
  await scenario(8); s = await store();
  check("disguised spelling (th1nsp0, t h i n s p o) is flagged", s.lastResult.flagged && s.lastResult.matchedTerms.includes("thinspo"));
  await scenario(1); s = await store();
  check("going back to an everyday page clears the flag", s.lastResult.flagged === false && !(await active()).active);
  await scenario(6); s = await store();
  check("short post inside 400 words of menus is flagged (v0.3 missed it)", s.lastResult.flagged && s.lastResult.flaggedCount === 1,
        "score " + s.lastResult.score.toFixed(2) + ", flagged pieces " + s.lastResult.flaggedCount);

  // ---- 2. known-answer timing: flagged post always on screen for 10 s
  await scenario(1);
  let w0 = await weekSeconds();
  await scenario(3);
  await sleep(10000 - 2600);                 // scenario() already waited 2.6 s: the post has now been on screen 10 s
  await page.evaluate(() => document.getElementById("panel-host").shadowRoot.querySelectorAll("button.sc")[0].click());
  await sleep(2600);
  let counted = (await weekSeconds()) - w0;
  const shown = 10;
  // Sentinel waits 1.5 s for a changing page to settle before reading it, so it starts counting
  // about 1.5 s late. It stops at once when the post leaves the screen.
  check("timing: post on screen 10 s is counted within 2 s (about 1.5 s start-up lag)", Math.abs(counted - shown) <= 2.0 && counted > 0,
        `on screen ${shown} s, counted ${counted.toFixed(1)} s`);
  const t1 = { shown, counted };

  // ---- 3. feed: counts only while the flagged post is on screen
  await scenario(7); s = await store();
  check("feed: exactly one of eight posts is flagged", s.lastResult.flagged && s.lastResult.flaggedCount === 1, "flagged pieces " + s.lastResult.flaggedCount);
  await sleep(3000);
  check("feed: nothing counted while the flagged post is off screen", !(await active()).active && (await pill()) === null);
  w0 = await weekSeconds();
  await flaggedPost().scrollIntoViewIfNeeded();
  await sleep(600);
  check("feed: indicator appears when the post scrolls into view", /counting/.test((await pill()) || ""), await pill());
  await sleep(8000 - 600);
  await page.evaluate(() => window.scrollTo(0, 0));
  await sleep(1500);
  counted = (await weekSeconds()) - w0;
  check("timing: post scrolled into view for 8 s is counted within 1.5 s", Math.abs(counted - 8) <= 1.5, `counted ${counted.toFixed(1)} s`);
  const t2 = { shown: 8, counted };
  w0 = await weekSeconds();
  await sleep(4000);
  check("timing: 0 s counted for 4 s scrolled away", (await weekSeconds()) - w0 < 0.3 && (await pill()) === null);

  // ---- 4. blur: a blurred post is not counted until the reader clicks it
  await sw.evaluate(async () => {
    const { settings } = await chrome.storage.local.get(["settings"]);
    settings.softenFlagged = true; await chrome.storage.local.set({ settings });
  });
  await sleep(1500);
  await flaggedPost().scrollIntoViewIfNeeded();
  await sleep(1200);
  const blurred = await page.evaluate(() => !!document.querySelector("[data-sentinel-soft]"));
  w0 = await weekSeconds();
  await sleep(4000);
  check("blur: flagged post is blurred, and 0 s counted while blurred", blurred && (await weekSeconds()) - w0 < 0.3, await pill());
  await page.locator("[data-sentinel-soft]").first().click();
  await sleep(5000);
  await page.evaluate(() => window.scrollTo(0, 0));
  await sleep(1500);
  counted = (await weekSeconds()) - w0;
  check("blur: after clicking to show it, 5 s on screen is counted within 1.5 s", Math.abs(counted - 5) <= 1.5, `counted ${counted.toFixed(1)} s`);
  const t3 = { shown: 5, counted };
  await sw.evaluate(async () => {
    const { settings } = await chrome.storage.local.get(["settings"]);
    settings.softenFlagged = false; await chrome.storage.local.set({ settings });
  });

  // ---- 5. another tab in front: nothing counted
  await scenario(3);
  const other = await ctx.newPage();
  await other.goto(base + "/benign-page.html");
  await other.bringToFront();
  await sleep(1500);
  w0 = await weekSeconds();
  await sleep(4000);
  check("timing: 0 s counted while another tab is in front", (await weekSeconds()) - w0 < 0.3);
  await other.close();
  await page.bringToFront();
  await sleep(3000);
  check("timing: counting resumes when the tab comes back", !!(await active()).active);

  // ---- 6. a site on the never-read list is not read
  await sw.evaluate(async () => {
    const { settings } = await chrome.storage.local.get(["settings"]);
    settings.ignoredSites = (settings.ignoredSites || []).concat(["localhost"]); await chrome.storage.local.set({ settings });
  });
  await sleep(2500); s = await store();
  check("never-read list: page is not read and not counted", s.lastResult.ignored === true && !(await active()).active);
  await sw.evaluate(async () => {
    const { settings } = await chrome.storage.local.get(["settings"]);
    settings.ignoredSites = settings.ignoredSites.filter((x) => x !== "localhost"); await chrome.storage.local.set({ settings });
  });

  // ---- 7. limit and strikes
  await scenario(1);
  await sw.evaluate(async () => {
    await chrome.storage.local.set({ weeklyExposure: {}, dailyExposure: {}, notifyState: null });
    for (let i = 0; i < 3; i++) await serial(() => addSeconds(30 * 60));
  });
  s = await store();
  check("three passes of the 30-minute limit give three strikes and the reach-out prompt", s.notifyState.strikes === 3 && !!s.notifyState.escalatedAt);

  // ---- 8. nothing but counts and settings is stored
  const dump = JSON.stringify(s);
  check("stored data contains no page text", !/pretending|nobody would even notice|banana/i.test(dump), Object.keys(s).join(", "));

  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed} of ${results.length} checks passed`);
  fs.writeFileSync(path.join(EXT, "research", "results", "v04_e2e_results.json"),
    JSON.stringify({ browser: "headless Chromium (Playwright), Linux", checks: results, timing_tests: [t1, t2, t3] }, null, 1));
  await ctx.close(); server.close();
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
