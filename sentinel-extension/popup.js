// popup.js -- the main Sentinel screen.
const $ = (id) => document.getElementById(id);
const DAY_LETTERS = ["S", "M", "T", "W", "T", "F", "S"];

let live = { tracking: false, seconds: 0 };
let currentSettings = {};   // refreshed once a second from the background script

async function render() {
  const store = await chrome.storage.local.get([
    "weeklyExposure", "dailyExposure", "settings", "notifyState",
    "lastResult", "modelInfo", "profile",
  ]);
  currentSettings = Object.assign({}, store.settings || {});
  const settings = Object.assign({ weeklyThresholdMinutes: DEFAULT_THRESHOLD_MIN }, store.settings || {});
  const limit = clampThreshold(settings.weeklyThresholdMinutes);
  const profile = store.profile || {};
  const now = new Date();
  const wk = weekKey(now);
  const liveSec = live.tracking ? live.seconds : 0;

  // --- weekly total (saved time + the stretch being timed right now) ---
  const weekSec = ((store.weeklyExposure || {})[wk] || 0) + liveSec;
  const minutes = weekSec / 60;
  $("weekMinutes").textContent = minutes.toFixed(1) + " min";
  $("progressFill").style.width = Math.min(100, (minutes / limit) * 100) + "%";
  $("progressFill").classList.toggle("over", minutes >= limit);
  $("progressCaption").textContent = `${minutes.toFixed(1)} of ${limit} min limit`;

  const liveEl = $("live");
  liveEl.classList.toggle("on", live.tracking);
  liveEl.textContent = live.tracking
    ? `Counting now \u00b7 ${formatDuration(live.seconds)}`
    : "Not counting right now";

  // --- day-by-day bars for this week ---
  const daily = store.dailyExposure || {};
  const keys = weekDayKeys(now);
  const today = dayKey(now);
  const secs = keys.map((k) => (daily[k] || 0) + (k === today ? liveSec : 0));
  const maxSec = Math.max(300, ...secs);        // at least a 5-minute scale
  const daysEl = $("days");
  daysEl.innerHTML = "";
  keys.forEach((k, i) => {
    const d = document.createElement("div");
    d.className = "day" + (k === today ? " today" : "");
    d.title = `${k}: ${(secs[i] / 60).toFixed(1)} min`;
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.style.height = Math.round((secs[i] / maxSec) * 40) + "px";
    const lbl = document.createElement("div");
    lbl.className = "lbl";
    lbl.textContent = DAY_LETTERS[i];
    d.appendChild(bar); d.appendChild(lbl);
    daysEl.appendChild(d);
  });

  // --- strikes (only this week's count) ---
  const ns = store.notifyState;
  const strikes = ns && ns.weekKey === wk ? ns.strikes : 0;
  document.querySelectorAll(".sdot").forEach((el, i) => el.classList.toggle("on", i < strikes));
  $("strikesLabel").textContent = `${strikes} of 3 strikes`;
  document.querySelector(".strikes").classList.toggle("alert", strikes >= 3);
  document.querySelector(".sdots").classList.toggle("alert", strikes >= 3);

  // --- reach-out panel at 3+ strikes ---
  const esc = $("escalation");
  esc.hidden = strikes < 3;
  if (strikes >= 3) {
    const who = (profile.confidantName || "").trim();
    const ready = !!who && !!profile.confidantConsent;
    const link = ready ? buildSendLink(profile, limit) : null;
    const send = $("sendLink");
    if (ready) {
      $("escBody").textContent =
        `You've passed your weekly limit ${strikes} times. You chose ${who} as someone you trust.`;
      $("escNote").textContent = link
        ? `Opens your own ${link.kind === "email" ? "email" : "messages"} app with the message written. Nothing is sent until you press send.`
        : `Add ${who}'s email or phone in Settings to open a ready-made message, or copy it here.`;
    } else if (who) {
      $("escBody").textContent =
        `You've passed your weekly limit ${strikes} times. Before Sentinel can help you reach out to ${who}, ` +
        `confirm in Settings that they agreed to be your support person.`;
      $("escNote").textContent = "";
    } else {
      $("escBody").textContent =
        `You've passed your weekly limit ${strikes} times. Add someone you trust in Settings, ` +
        `so Sentinel can help you reach out.`;
      $("escNote").textContent = "";
    }
    if (ns && ns.reachedOutAt && ready) {
      $("escNote").textContent = `You opened a message to ${who} on ${new Date(ns.reachedOutAt).toLocaleDateString()}. ` +
        "Well done for reaching out.";
    }
    send.hidden = !link;
    if (link) { send.href = link.href; send.textContent = link.label; }
    $("msgPreview").textContent = buildConfidantMessage(profile, limit);
    $("copyBtn").disabled = !ready;
    $("previewBtn").disabled = !ready;
    if (!ready) $("msgPreview").hidden = true;
  }

  // --- detection method controls ---
  const hasModel = !!store.modelInfo;
  const modeSelect = $("modeSelect");
  modeSelect.querySelector('option[value="ml"]').disabled = !hasModel;
  modeSelect.querySelector('option[value="hybrid"]').disabled = !hasModel;
  if (document.activeElement !== modeSelect) {
    modeSelect.value = hasModel ? (settings.classifierMode || "hybrid") : "keywords";
  }
  $("allowlistToggle").checked = !!settings.useAllowlist;
  $("modelInfo").textContent = hasModel
    ? `Text model: ${store.modelInfo.features.toLocaleString()} words and word pairs, cutoff ${store.modelInfo.cutoff}. Trained on ${store.modelInfo.trainedOn}.`
    : "No text model found, so only the keyword list is used.";

  $("softenToggle").checked = !!settings.softenFlagged;

  const lr = store.lastResult;
  const box = $("lastResult");
  const why = $("whyWords");
  why.hidden = true;
  if (lr && lr.ignored) {
    box.textContent = `Not read. ${lr.hostname} is on your never-read list.`;
    box.className = "last-result clear";
  } else if (lr) {
    const site = lr.hostname || "this local file";
    if (lr.flagged) {
      const n = lr.flaggedCount || 0;
      const what = n > 1 ? `${n} parts of this page are flagged` : n === 1 ? "1 part of this page is flagged" : "This page is flagged";
      const state = live.tracking ? "It is on screen, so time is counting."
        : settings.softenFlagged ? "Not counting: it is blurred or off screen."
        : "Not counting: it is not on screen right now.";
      box.textContent = `${what} (${site}). ${state}`;
      box.className = "last-result flagged";
      const reasons = [];
      if (lr.matchedTerms && lr.matchedTerms.length) reasons.push(`listed term: ${lr.matchedTerms.join(", ")}`);
      if (lr.score !== null && lr.topWords && lr.topWords.length) {
        reasons.push(`text model score ${lr.score.toFixed(2)}, pushed up by the words: ${lr.topWords.join(", ")}`);
      }
      if (reasons.length) {
        why.textContent = "Why: " + reasons.join("; ") + ". The model reads vocabulary, not meaning, so it can be wrong.";
        why.hidden = false;
      }
    } else {
      let t = `Nothing flagged on ${site}.`;
      if (lr.suppressedBy && lr.suppressedBy.length) t = `Not flagged on ${site}: it looks like protective content.`;
      else if (lr.score !== null && lr.piecesRead) t += ` Read ${lr.piecesRead} piece${lr.piecesRead === 1 ? "" : "s"} of writing; highest score ${lr.score.toFixed(2)}.`;
      box.textContent = t;
      box.className = "last-result clear";
    }
  }
  refreshIgnoreRow();

  if (document.activeElement !== $("thresholdInput")) $("thresholdInput").value = limit;
}

// "Stop scanning this site": shown for the website in the current tab.
async function activeSiteHost() {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const u = new URL(tab.url);
    return u.protocol === "http:" || u.protocol === "https:" ? normalizeHost(u.hostname) : "";
  } catch (e) { return ""; }
}

async function refreshIgnoreRow() {
  const host = await activeSiteHost();
  const row = $("ignoreRow");
  if (!host) { row.hidden = true; return; }
  row.hidden = false;
  const list = getIgnoredSites(currentSettings);
  if (isIgnoredHost(host, list)) {
    $("ignoreBtn").hidden = true;
    $("ignoreNote").textContent = `Not scanning ${host}. Change this in Settings.`;
  } else {
    $("ignoreBtn").hidden = false;
    $("ignoreBtn").textContent = `Stop scanning ${host}`;
    $("ignoreBtn").dataset.host = host;
    $("ignoreNote").textContent = "";
  }
}

async function ignoreSite(host) {
  const { settings = {} } = await chrome.storage.local.get(["settings"]);
  const list = getIgnoredSites(settings).slice();
  if (!isIgnoredHost(host, list)) list.push(normalizeHost(host));
  settings.ignoredSites = list;
  await chrome.storage.local.set({ settings });
  $("ignoreNote").textContent = `Added ${host} \u2713`;
  $("ignoreBtn").hidden = true;
  setTimeout(render, 1200);
}

async function pollLive() {
  try {
    const res = await chrome.runtime.sendMessage({ type: "GET_LIVE" });
    if (res) live = res;
  } catch (e) { /* worker restarting; try again next tick */ }
  render();
}

async function saveSetting(key, value) {
  const { settings = {} } = await chrome.storage.local.get(["settings"]);
  settings[key] = value;
  await chrome.storage.local.set({ settings });
  setTimeout(render, 500);
}

// --- controls ---
$("settingsBtn").addEventListener("click", () => chrome.runtime.openOptionsPage());
$("modeSelect").addEventListener("change", (e) => saveSetting("classifierMode", e.target.value));
$("allowlistToggle").addEventListener("change", (e) => saveSetting("useAllowlist", e.target.checked));
$("softenToggle").addEventListener("change", (e) => saveSetting("softenFlagged", e.target.checked));

// Remember that the user opened a message to their trusted person (the date only).
$("sendLink").addEventListener("click", async () => {
  const { notifyState } = await chrome.storage.local.get(["notifyState"]);
  if (notifyState) {
    notifyState.reachedOutAt = Date.now();
    await chrome.storage.local.set({ notifyState });
  }
});
$("saveBtn").addEventListener("click", async () => {
  await saveSetting("weeklyThresholdMinutes", clampThreshold($("thresholdInput").value));
});

$("ignoreBtn").addEventListener("click", () => ignoreSite($("ignoreBtn").dataset.host));

$("previewBtn").addEventListener("click", () => {
  const p = $("msgPreview");
  p.hidden = !p.hidden;
  $("previewBtn").textContent = p.hidden ? "Preview" : "Hide";
});

$("copyBtn").addEventListener("click", async () => {
  const text = $("msgPreview").textContent;
  try {
    await navigator.clipboard.writeText(text);
  } catch (e) {
    const ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
  }
  $("copyBtn").textContent = "Copied \u2713";
  setTimeout(() => ($("copyBtn").textContent = "Copy message"), 2000);
});

// --- demo tools ---
async function demoAdd(seconds) {
  await chrome.runtime.sendMessage({ type: "DEMO_ADD", seconds });
  setTimeout(render, 300);
}
$("simLimit").addEventListener("click", async () => {
  const { settings = {} } = await chrome.storage.local.get(["settings"]);
  demoAdd(clampThreshold(settings.weeklyThresholdMinutes) * 60);
});
$("addMinute").addEventListener("click", () => demoAdd(60));
$("resetBtn").addEventListener("click", async () => {
  const now = new Date();
  const wk = weekKey(now);
  const { weeklyExposure = {}, dailyExposure = {} } =
    await chrome.storage.local.get(["weeklyExposure", "dailyExposure"]);
  weeklyExposure[wk] = 0;
  weekDayKeys(now).forEach((k) => delete dailyExposure[k]);
  await chrome.storage.local.set({
    weeklyExposure, dailyExposure,
    notifyState: { weekKey: wk, lastBucket: 0, strikes: 0, escalatedAt: null },
  });
  render();
});

pollLive();
setInterval(pollLive, 1000);
