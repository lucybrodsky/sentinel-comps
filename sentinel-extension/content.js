// content.js
// Runs inside every web page. It
//   1. splits the visible page into blocks of text (blocks.js),
//   2. sends them to the background script, which decides which blocks (if
//      any) are flagged,
//   3. watches whether a flagged block is actually ON SCREEN, so time is
//      counted only while the reader can see it,
//   4. shows a small indicator while time is being counted, and
//   5. if the user turned it on, softens (blurs) flagged blocks until clicked.
//
// The page text is only ever sent to this extension's own background
// script, on this computer. It is never stored and never leaves the device.

// Sites the user does not want scanned (webmail and similar by default).
// On these sites the page text is never even read.
let ignoredSites = DEFAULT_IGNORED_SITES;
try {
  chrome.storage.local.get(["settings"]).then(({ settings }) => {
    ignoredSites = getIgnoredSites(settings || {});
  }).catch(() => {});
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && changes.settings) ignoredSites = getIgnoredSites(changes.settings.newValue || {});
  });
} catch (e) { /* extension reloaded while this page was open */ }
const pageIsIgnored = () => isIgnoredHost(location.hostname, ignoredSites);

// ---------------------------------------------------------------------
// State
// ---------------------------------------------------------------------
const MAX_SEND = 2500;          // most blocks sent per scan (a very long feed is scanned around the screen)
let scanId = 0;                 // so a slow, out-of-date answer is ignored
let lastSignature = null;       // skip re-sending a page that has not changed
let lastEls = [];               // the page element of each block in the last scan
let lastWindowed = false;       // the last scan covered only part of a very long page
let pageFlagged = false;
let wholePage = false;          // flagged, but not tied to particular blocks
let flaggedEls = [];
let onScreen = false;           // a flagged block is visible right now
let showPill = true;
let softenOn = false;
const visibleNow = new Set();
const softened = new Set();
const revealed = new WeakSet(); // blocks the user chose to un-blur

// ---------------------------------------------------------------------
// The on-page indicator. Lives in a shadow root attached to <html> (not
// <body>), so the page's own styles can't break it, and so it never
// shows up in the text we read or triggers our own change-watcher.
// ---------------------------------------------------------------------
let indicator = null;
let dismissed = false;

function showIndicator(text) {
  if (dismissed) return;
  if (indicator) { indicator.shadowRoot.getElementById("msg").textContent = text; return; }
  const host = document.createElement("div");
  host.setAttribute("data-sentinel-indicator", "");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      :host { all: initial; }
      .pill {
        position: fixed; right: 16px; bottom: 16px; z-index: 2147483647;
        display: flex; align-items: center; gap: 8px;
        background: #1b2a4a; color: #fff; border-radius: 999px;
        padding: 8px 8px 8px 12px; font: 12px/1.2 -apple-system, "Segoe UI", Arial, sans-serif;
        box-shadow: 0 2px 10px rgba(0,0,0,.25); opacity: .95;
      }
      .dot { width: 8px; height: 8px; border-radius: 50%; background: #2fb59b; }
      button {
        all: unset; cursor: pointer; width: 20px; height: 20px; border-radius: 50%;
        text-align: center; line-height: 20px; color: #a8c5bc; font-size: 14px;
      }
      button:hover { background: rgba(255,255,255,.15); color: #fff; }
      @media print { .pill { display: none; } }
    </style>
    <div class="pill" role="status">
      <span class="dot"></span>
      <span id="msg"></span>
      <button type="button" aria-label="Hide for this page">×</button>
    </div>`;
  root.querySelector("button").addEventListener("click", () => {
    dismissed = true;
    hideIndicator();
  });
  root.getElementById("msg").textContent = text;
  document.documentElement.appendChild(host);
  indicator = host;
}

function hideIndicator() {
  if (indicator) { indicator.remove(); indicator = null; }
}

function refreshIndicator() {
  const showing = showPill && document.visibilityState === "visible";
  let blurredInView = false;
  for (const el of visibleNow) if (softened.has(el)) { blurredInView = true; break; }
  if (showing && pageFlagged && onScreen) showIndicator("Sentinel is counting: flagged content is on screen");
  else if (showing && pageFlagged && blurredInView) showIndicator("Sentinel blurred a flagged post. Click it to show it.");
  else hideIndicator();
}

// ---------------------------------------------------------------------
// Is a flagged block on screen?
// ---------------------------------------------------------------------
function countsAsVisible(entry) {
  if (!entry.isIntersecting) return false;
  return entry.intersectionRatio >= 0.25 || entry.intersectionRect.height >= 48;
}

const io = new IntersectionObserver((entries) => {
  for (const e of entries) {
    if (countsAsVisible(e)) visibleNow.add(e.target); else visibleNow.delete(e.target);
  }
  updateOnScreen();
}, { threshold: [0, 0.25, 0.5, 1] });

// Same test, done immediately (the observer answers a moment later).
function visibleByRect(el) {
  if (!el.isConnected) return false;
  const r = el.getBoundingClientRect();
  if (r.width === 0 && r.height === 0) return false;
  const vh = window.innerHeight || document.documentElement.clientHeight;
  const vw = window.innerWidth || document.documentElement.clientWidth;
  const h = Math.min(r.bottom, vh) - Math.max(r.top, 0);
  const w = Math.min(r.right, vw) - Math.max(r.left, 0);
  if (h <= 0 || w <= 0) return false;
  return h >= 48 || (r.height > 0 && h / r.height >= 0.25);
}

function sendView() {
  try {
    chrome.runtime.sendMessage({ type: "VIEW", onScreen: onScreen, visible: document.visibilityState === "visible" })
      .catch(() => {});
  } catch (e) { /* extension reloaded */ }
}

function updateOnScreen(forceSend) {
  for (const el of Array.from(visibleNow)) if (!el.isConnected) visibleNow.delete(el);
  // A post that is still blurred is not being read, so it does not count.
  let seen = 0;
  for (const el of visibleNow) if (!softened.has(el)) seen++;
  const now = pageFlagged && (wholePage || seen > 0);
  const changed = now !== onScreen;
  onScreen = now;
  refreshIndicator();
  if (changed || forceSend) sendView();
}

// ---------------------------------------------------------------------
// Optional: soften flagged blocks until the user clicks them.
// ---------------------------------------------------------------------
function ensureSoftenStyle() {
  if (document.getElementById("sentinel-soften-style")) return;
  const st = document.createElement("style");
  st.id = "sentinel-soften-style";
  st.textContent = "[data-sentinel-soft]{filter:blur(7px)!important;cursor:pointer!important;" +
    "user-select:none!important;transition:filter .15s}";
  (document.head || document.documentElement).appendChild(st);
}

function applySoften() {
  const want = new Set(softenOn ? flaggedEls.filter((el) => !revealed.has(el)) : []);
  for (const el of Array.from(softened)) {
    if (!want.has(el)) { el.removeAttribute("data-sentinel-soft"); softened.delete(el); }
  }
  if (want.size) ensureSoftenStyle();
  for (const el of want) {
    if (!softened.has(el) || !el.hasAttribute("data-sentinel-soft")) {
      el.setAttribute("data-sentinel-soft", "");
      el.setAttribute("data-sentinel-hint", "Softened by Sentinel. Click to show.");
      softened.add(el);
    }
  }
}

// First click on a softened block shows it (and does not follow links inside it).
document.addEventListener("click", (e) => {
  const el = e.target && e.target.closest ? e.target.closest("[data-sentinel-soft]") : null;
  if (!el) return;
  e.preventDefault(); e.stopPropagation();
  el.removeAttribute("data-sentinel-soft");
  softened.delete(el); revealed.add(el);
  updateOnScreen();
}, true);

// ---------------------------------------------------------------------
// Scanning the page
// ---------------------------------------------------------------------
function signature(blocks) {
  let h = 5381;
  for (const b of blocks) {
    const t = b.t;
    h = ((h << 5) + h + t.length) | 0;
    for (let i = 0; i < t.length; i += 7) h = ((h << 5) + h + t.charCodeAt(i)) | 0;
  }
  return blocks.length + ":" + h;
}

// On a very long page, keep the blocks around what is on screen.
function windowAroundScreen(blocks, els) {
  if (blocks.length <= MAX_SEND) return { blocks, els, windowed: false };
  let lo = 0, hi = els.length - 1;
  while (lo < hi) {                                   // first block at or below the top of the screen
    const mid = (lo + hi) >> 1;
    if (els[mid].getBoundingClientRect().bottom < 0) lo = mid + 1; else hi = mid;
  }
  const start = Math.max(0, Math.min(lo - 500, blocks.length - MAX_SEND));
  return { blocks: blocks.slice(start, start + MAX_SEND), els: els.slice(start, start + MAX_SEND), windowed: true };
}

function applyVerdict(id, els, res) {
  if (id !== scanId || !res) return;                 // a newer scan is on its way
  lastEls = els;
  pageFlagged = !!res.flagged;
  wholePage = !!res.wholePage;
  showPill = res.indicator !== false;
  softenOn = !!res.soften;
  const next = pageFlagged ? (res.flaggedBlocks || []).map((i) => els[i]).filter(Boolean) : [];
  const nextSet = new Set(next);
  for (const el of flaggedEls) if (!nextSet.has(el)) { io.unobserve(el); visibleNow.delete(el); }
  const had = new Set(flaggedEls);
  for (const el of next) if (!had.has(el)) io.observe(el);
  flaggedEls = next;
  for (const el of next) { if (visibleByRect(el)) visibleNow.add(el); else visibleNow.delete(el); }
  applySoften();
  updateOnScreen(true);
}

let ignoredNotified = false;
function scan(force) {
  let msg, els = [];
  if (pageIsIgnored()) {
    // On an ignored site the text is never read. Tell the background script once.
    if (ignoredNotified && !force) return;
    ignoredNotified = true;
    msg = { type: "PAGE_BLOCKS", hostname: location.hostname, blocks: [], ignored: true,
            visible: document.visibilityState === "visible" };
  } else {
    ignoredNotified = false;
    const all = sentinelExtractBlocks(document.body);
    const w = windowAroundScreen(all.blocks, all.els);
    lastWindowed = w.windowed;
    const sig = signature(w.blocks);
    if (!force && sig === lastSignature) return;
    lastSignature = sig;
    els = w.els;
    msg = { type: "PAGE_BLOCKS", hostname: location.hostname, blocks: w.blocks,
            visible: document.visibilityState === "visible" };
  }
  const id = ++scanId;
  try {
    chrome.runtime.sendMessage(msg).then((res) => applyVerdict(id, els, res)).catch(() => {});
  } catch (e) {
    // Extension was reloaded while this page was open -- ignore.
  }
}

// Initial read, after a short delay so single-page apps have time to render.
setTimeout(() => scan(true), 800);

// Tell the background script when the tab is shown or hidden.
document.addEventListener("visibilitychange", () => {
  refreshIndicator();
  sendView();
  if (document.visibilityState === "visible") scan(true);
});

// Heartbeat: re-check every 20 seconds while the page is visible. This
// lets the background script recover its place if Chrome shut it down
// while the user was reading a page that never changes.
setInterval(() => {
  if (document.visibilityState === "visible") scan(true);
}, 20000);

// Debounced change-watcher: sites like TikTok and Instagram load new
// content without a page navigation, so re-read after things settle.
let debounceTimer = null;
const observer = new MutationObserver(() => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => scan(false), 1500);
});
if (document.body) observer.observe(document.body, { childList: true, subtree: true, characterData: true });

// On a very long page only the part around the screen is scanned, so scan
// again after the reader scrolls.
let scrollTimer = null;
window.addEventListener("scroll", () => {
  if (!lastWindowed) return;
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => scan(false), 1000);
}, { passive: true });

// The background script asks for a fresh read after the user changes a setting.
chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.type === "RESEND") scan(true);
});

// Setup self-check: lets the local demo page confirm Sentinel can see it.
// Only set for local files and localhost, never on real websites.
if (location.protocol === "file:" || location.hostname === "localhost") {
  document.documentElement.setAttribute("data-sentinel", "active");
}
