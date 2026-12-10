// background.js
// The "brain" of Sentinel. Runs as a Manifest V3 service worker.
//
// Responsibilities:
//   1. Judge the blocks of page text sent by content scripts (classifier.js)
//      and tell the page WHICH blocks were flagged.
//   2. Track cumulative time near FLAGGED content, only while a flagged
//      block is actually on the user's screen, in the tab they are looking at.
//   3. Compare the weekly total to the user's limit and run the graduated
//      "strikes" system, ending in a prompt to reach out to a trusted person.
//
// IMPORTANT DESIGN NOTE: Chrome shuts this worker down after a few seconds
// of inactivity and restarts it when something happens. Anything kept only
// in variables is lost. So the timing state (which tab is being timed and
// since when) is saved to chrome.storage.session after every change, and
// reloaded on demand. All state changes also go through serial(), a queue
// that runs one change at a time so overlapping events can't overwrite
// each other.

importScripts("shared.js", "classifier.js");

// ---------------------------------------------------------------------
// Classifier setup
// ---------------------------------------------------------------------
let MODEL = null;
const modelReady = fetch(chrome.runtime.getURL("model/model.json"))
  .then((r) => (r.ok ? r.json() : null))
  .then((m) => { MODEL = m; })
  .catch(() => { MODEL = null; });

async function getSettings() {
  const { settings } = await chrome.storage.local.get(["settings"]);
  return Object.assign({ weeklyThresholdMinutes: DEFAULT_THRESHOLD_MIN, showIndicator: true, softenFlagged: false }, settings || {});
}

async function getClassifierOptions(settings) {
  await modelReady;
  let mode = settings.classifierMode || (MODEL ? "hybrid" : "keywords");
  if (!MODEL) mode = "keywords";
  return {
    model: mode === "keywords" ? null : MODEL,
    hybrid: mode === "hybrid",
    useAllowlist: !!settings.useAllowlist,
  };
}

// ---------------------------------------------------------------------
// Persistent timing state + serial queue
// ---------------------------------------------------------------------
// S = { active: { tabId, start } | null,   which tab is being timed, since when (ms)
//       flags:  { [tabId]: { flagged, hostname,
//                            onScreen: a flagged block is visible in the tab,
//                            visible:  the tab itself is showing } } }
let S = null;
let queue = Promise.resolve();

function serial(fn) {
  const run = queue.then(fn);
  queue = run.catch(() => {});
  return run;
}

async function loadState() {
  if (!S) {
    const r = await chrome.storage.session.get("sentinel");
    S = r.sentinel || { active: null, flags: {} };
  }
  return S;
}
async function saveState() {
  await chrome.storage.session.set({ sentinel: S });
}

// While the toolbar popup is open, Chrome can report that the browser
// window "lost focus" (the popup takes it). The popup asks for live info
// once a second, so a recent request means the user is right here.
let popupSeenAt = 0;
const popupIsOpen = () => Date.now() - popupSeenAt < 3500;

// Is a Chrome window currently the one the user is working in?
async function browserHasFocus() {
  if (popupIsOpen()) return true;
  try {
    const w = await chrome.windows.getLastFocused();
    return !!(w && w.focused);
  } catch (e) {
    return false;
  }
}

// ---------------------------------------------------------------------
// Time accounting (always call these from inside serial())
// ---------------------------------------------------------------------
async function addSeconds(seconds) {
  const now = new Date();
  const wk = weekKey(now), dk = dayKey(now);
  const store = await chrome.storage.local.get(["weeklyExposure", "dailyExposure"]);
  const weekly = store.weeklyExposure || {};
  const daily = store.dailyExposure || {};
  weekly[wk] = (weekly[wk] || 0) + seconds;
  daily[dk] = (daily[dk] || 0) + seconds;
  // Keep about 8 weeks of daily history.
  const cutoff = dayKey(new Date(now.getTime() - 56 * 86400000));
  for (const k of Object.keys(daily)) if (k < cutoff) delete daily[k];
  await chrome.storage.local.set({ weeklyExposure: weekly, dailyExposure: daily });
  await checkThreshold(weekly[wk], wk);
}

// Stop timing and bank the elapsed time.
async function commitActive() {
  const st = await loadState();
  if (!st.active) return;
  const elapsedMs = Date.now() - st.active.start;
  st.active = null;
  await saveState();            // clear first, so a crash can't double count
  if (elapsedMs >= 500) await addSeconds(elapsedMs / 1000);
}

// Should `tabId` be timed right now? Only if a flagged block is on screen,
// in the tab the user is looking at, in a focused browser window.
async function shouldTime(tabId) {
  const st = await loadState();
  const f = st.flags[tabId];
  if (!f || !f.flagged || !f.onScreen || f.visible === false) return false;
  const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!(tabs[0] && tabs[0].id === tabId)) return false;
  return browserHasFocus();
}

// Start or stop the timer for `tabId` so it matches shouldTime().
async function syncTimer(tabId) {
  const st = await loadState();
  if (await shouldTime(tabId)) {
    if (!st.active || st.active.tabId !== tabId) {
      await commitActive();
      st.active = { tabId, start: Date.now() };
      await saveState();
    }
  } else if (st.active && st.active.tabId === tabId) {
    await commitActive();
  }
}

// ---------------------------------------------------------------------
// Browser events
// ---------------------------------------------------------------------
chrome.tabs.onActivated.addListener(({ tabId }) => serial(async () => {
  await commitActive();
  await syncTimer(tabId);
}));

chrome.tabs.onRemoved.addListener((tabId) => serial(async () => {
  const st = await loadState();
  if (st.active && st.active.tabId === tabId) await commitActive();
  delete st.flags[tabId];
  await saveState();
}));

// A full page load in a tab: stop timing it and forget its old verdict.
// The new page's content script will report a fresh verdict. This matters
// for pages Sentinel cannot read at all (new-tab page, chrome:// pages),
// which would otherwise keep the old flagged timer running.
chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status !== "loading") return;
  serial(async () => {
    const st = await loadState();
    if (st.active && st.active.tabId === tabId) await commitActive();
    if (st.flags[tabId]) { delete st.flags[tabId]; await saveState(); }
  });
});

// The user switched to another app (or came back).
chrome.windows.onFocusChanged.addListener((windowId) => serial(async () => {
  if (windowId === chrome.windows.WINDOW_ID_NONE) {
    if (!popupIsOpen()) await commitActive();   // popup opening is not "walking away"
    return;
  }
  const tabs = await chrome.tabs.query({ active: true, windowId });
  if (tabs[0]) {
    await commitActive();
    await syncTimer(tabs[0].id);
  }
}));

// Once a minute: bank the time so far on a long stay, keep the toolbar
// badge fresh, and make sure the worker has not lost its place.
function ensureAlarm() {
  chrome.alarms.get("tick").then((a) => {
    if (!a) chrome.alarms.create("tick", { periodInMinutes: 1 });
  });
}
ensureAlarm();

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name !== "tick") return;
  serial(async () => {
    const st = await loadState();
    if (st.active) {
      if (await browserHasFocus()) {
        const now = Date.now();
        const elapsedMs = now - st.active.start;
        st.active.start = now;
        await saveState();
        await addSeconds(elapsedMs / 1000);
      } else {
        await commitActive();
      }
    }
    await refreshBadge();
  });
});

// ---------------------------------------------------------------------
// Messages from content scripts and the popup
// ---------------------------------------------------------------------
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "PAGE_BLOCKS" && sender.tab) {
    handlePageBlocks(msg, sender.tab.id)
      .then(sendResponse)
      .catch(() => sendResponse(null));
    return true;
  }
  if (msg && msg.type === "VIEW" && sender.tab) {
    // The page reports whether a flagged block is on screen right now.
    const tabId = sender.tab.id;
    serial(async () => {
      const st = await loadState();
      const f = st.flags[tabId] || (st.flags[tabId] = { flagged: false });
      f.onScreen = !!msg.onScreen;
      f.visible = msg.visible !== false;
      await saveState();
      await syncTimer(tabId);
    }).then(() => sendResponse({ ok: true })).catch(() => sendResponse(null));
    return true;
  }
  if (msg && msg.type === "GET_LIVE") {
    popupSeenAt = Date.now();
    serial(async () => {
      const st = await loadState();
      return st.active
        ? { tracking: true, seconds: (Date.now() - st.active.start) / 1000, tabId: st.active.tabId }
        : { tracking: false, seconds: 0 };
    }).then(sendResponse).catch(() => sendResponse({ tracking: false, seconds: 0 }));
    return true;
  }
  if (msg && msg.type === "DEMO_ADD") {
    // Demo tools: add time as if it had been spent on flagged pages.
    serial(() => addSeconds(Number(msg.seconds) || 0))
      .then(() => sendResponse({ ok: true }))
      .catch(() => sendResponse({ ok: false }));
    return true;
  }
  return false;
});

async function handlePageBlocks(msg, tabId) {
  const settings = await getSettings();
  // Belt and braces: even if a page sends text, never classify an ignored site.
  const ignored = !!msg.ignored || isIgnoredHost(msg.hostname, getIgnoredSites(settings));
  let result;
  if (ignored) {
    result = { flagged: false, method: "ignored", score: null, matchedTerms: [], suppressedBy: [], topWords: [],
               flaggedBlocks: [], wholePage: false, segments: 0 };
  } else {
    const options = await getClassifierOptions(settings);
    result = classifyPage(Array.isArray(msg.blocks) ? msg.blocks : [], msg.hostname, options);
  }

  // A small summary for the popup. Never the page text itself. "topWords"
  // are the few words that pushed the model's score up, to explain a flag.
  await chrome.storage.local.set({
    lastResult: {
      hostname: msg.hostname,
      flagged: result.flagged,
      ignored: ignored,
      method: result.method,
      score: result.score,
      matchedTerms: result.matchedTerms,
      suppressedBy: result.suppressedBy,
      topWords: result.topWords || [],
      flaggedCount: result.flaggedBlocks.length,
      piecesRead: result.segments || 0,
      at: Date.now(),
    },
    modelInfo: MODEL ? { trainedOn: MODEL.trained_on, features: MODEL.coef.length, cutoff: MODEL.threshold } : null,
  });

  await serial(async () => {
    const st = await loadState();
    const f = st.flags[tabId] || (st.flags[tabId] = {});
    f.flagged = result.flagged;
    f.hostname = msg.hostname;
    if (msg.visible === false) f.visible = false;
    if (!result.flagged) f.onScreen = false;
    await saveState();
    // If the page is flagged, the content script now checks whether a
    // flagged block is on screen and reports it (VIEW); timing follows that.
    await syncTimer(tabId);
  });

  return {
    flagged: result.flagged,
    flaggedBlocks: result.flaggedBlocks,
    wholePage: result.wholePage,
    indicator: settings.showIndicator !== false,
    soften: !!settings.softenFlagged,
  };
}

// When classifier settings change, ask the open page to re-send itself so
// the change shows up immediately. Keep the toolbar badge in sync.
chrome.storage.onChanged.addListener(async (changes, area) => {
  if (area !== "local") return;
  if (changes.notifyState) refreshBadge();
  if (!changes.settings) return;
  const before = changes.settings.oldValue || {};
  const after = changes.settings.newValue || {};
  if (before.classifierMode === after.classifierMode &&
      before.useAllowlist === after.useAllowlist &&
      before.showIndicator === after.showIndicator &&
      !!before.softenFlagged === !!after.softenFlagged &&
      JSON.stringify(before.ignoredSites) === JSON.stringify(after.ignoredSites)) return;
  const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (tabs[0]) chrome.tabs.sendMessage(tabs[0].id, { type: "RESEND" }).catch(() => {});
});

// ---------------------------------------------------------------------
// Weekly limit + strikes
// ---------------------------------------------------------------------
async function checkThreshold(weekSeconds, wk) {
  const store = await chrome.storage.local.get(["settings", "notifyState", "profile"]);
  const settings = Object.assign({ weeklyThresholdMinutes: DEFAULT_THRESHOLD_MIN }, store.settings || {});
  const limit = clampThreshold(settings.weeklyThresholdMinutes);
  const profile = store.profile || {};

  // Strikes belong to a single week. A new week starts clean.
  let ns = store.notifyState;
  if (!ns || ns.weekKey !== wk) ns = { weekKey: wk, lastBucket: 0, strikes: 0, escalatedAt: null };

  const bucket = Math.floor(weekSeconds / 60 / limit);
  if (bucket >= 1 && bucket > ns.lastBucket) {
    ns.lastBucket = bucket;
    ns.strikes += 1;
    if (ns.strikes >= 3 && !ns.escalatedAt) ns.escalatedAt = Date.now();

    const who = (profile.confidantName || "").trim();
    let title, message;
    if (ns.strikes >= 3) {
      title = "Sentinel \u2014 time to reach out?";
      message = who
        ? `You've passed your weekly limit ${ns.strikes} times. Open Sentinel to let ${who} know you could use some support.`
        : `You've passed your weekly limit ${ns.strikes} times. Open Sentinel to set up a trusted person to reach out to.`;
    } else {
      title = "Sentinel \u2014 weekly limit reached";
      message = `You've passed your ${limit}-minute weekly limit (strike ${ns.strikes} of 3). A break can help. If you're struggling, call or text 988 (US).`;
    }
    chrome.notifications.create({ type: "basic", iconUrl: "icons/icon128.png", title, message });
  }
  await chrome.storage.local.set({ notifyState: ns });
  await refreshBadge();
}

async function refreshBadge() {
  const { notifyState } = await chrome.storage.local.get(["notifyState"]);
  const wk = weekKey(new Date());
  const n = notifyState && notifyState.weekKey === wk ? notifyState.strikes : 0;
  await chrome.action.setBadgeText({ text: n ? String(n) : "" });
  await chrome.action.setBadgeBackgroundColor({ color: n >= 3 ? "#C0392B" : "#E8734A" });
}

// ---------------------------------------------------------------------
// Install / startup
// ---------------------------------------------------------------------
chrome.runtime.onInstalled.addListener(async (details) => {
  const store = await chrome.storage.local.get(["settings", "profile"]);
  const settings = Object.assign(
    { weeklyThresholdMinutes: DEFAULT_THRESHOLD_MIN, showIndicator: true, softenFlagged: false },
    store.settings || {});
  if (!Array.isArray(settings.ignoredSites)) settings.ignoredSites = DEFAULT_IGNORED_SITES.slice();
  await chrome.storage.local.set({ settings, profile: store.profile || {} });
  ensureAlarm();
  await refreshBadge();
  // First install: open the setup page so the user can choose a limit and
  // a trusted person.
  if (details.reason === "install") chrome.runtime.openOptionsPage();
});
chrome.runtime.onStartup.addListener(() => { refreshBadge(); });
