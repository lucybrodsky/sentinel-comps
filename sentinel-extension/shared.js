// shared.js
// Small helpers used by the background script, the popup, and the settings
// page, so they all agree on dates, limits, and the confidant message.
// (Plain script, no modules, so it works with importScripts() and <script>.)

// Sites Sentinel never reads. Webmail, calendars and documents are full of
// other people's private messages, and scanning them is not needed for what
// Sentinel does, so the default is to leave them alone. Users can edit this
// list on the setup page or with "Stop scanning this site" in the popup.
const DEFAULT_IGNORED_SITES = [
  "mail.google.com", "outlook.live.com", "outlook.office.com", "outlook.office365.com",
  "mail.yahoo.com", "mail.proton.me", "calendar.google.com", "docs.google.com", "drive.google.com",
];

// "https://www.Example.com/path" -> "example.com"
function normalizeHost(h) {
  return String(h || "").trim().toLowerCase()
    .replace(/^[a-z]+:\/\//, "").replace(/[\/?#].*$/, "").replace(/^www\./, "");
}

// A site matches itself and its subdomains ("google.com" covers "mail.google.com").
function isIgnoredHost(hostname, list) {
  const h = normalizeHost(hostname);
  if (!h) return false;
  return (list || []).some((entry) => {
    const e = normalizeHost(entry);
    return e && (h === e || h.endsWith("." + e));
  });
}

function getIgnoredSites(settings) {
  return settings && Array.isArray(settings.ignoredSites) ? settings.ignoredSites : DEFAULT_IGNORED_SITES;
}

// The proposal's design: a built-in weekly limit that the user can lower
// but never raise.
const SYSTEM_MAX_THRESHOLD_MIN = 30;
const DEFAULT_THRESHOLD_MIN = 30;

function pad2(n) { return String(n).padStart(2, "0"); }

// "2026-10-25" in the user's LOCAL time (not UTC, which can shift the date).
function dayKey(date) {
  const d = new Date(date);
  return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
}

// Weeks run Sunday to Saturday and are named by their Sunday.
function weekStart(date) {
  const d = new Date(date);
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - d.getDay());
  return d;
}
function weekKey(date) { return dayKey(weekStart(date)); }

// The seven day keys (Sun..Sat) of the week containing `date`.
function weekDayKeys(date) {
  const start = weekStart(date);
  const keys = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    keys.push(dayKey(d));
  }
  return keys;
}

// 125 -> "2:05"
function formatDuration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  return Math.floor(s / 60) + ":" + pad2(s % 60);
}

function clampThreshold(value) {
  const n = Math.round(Number(value));
  if (!isFinite(n) || n < 1) return DEFAULT_THRESHOLD_MIN;
  return Math.min(SYSTEM_MAX_THRESHOLD_MIN, n);
}

// The message for the trusted person. The user sends it themselves, from
// their own email or texting app, so it is written in their voice. It never
// says what the user was viewing, only that they passed their own limit.
function buildConfidantMessage(profile, thresholdMin) {
  profile = profile || {};
  const user = (profile.userName || "").trim();
  const them = (profile.confidantName || "").trim() || "there";
  return (
    "Hi " + them + ",\n\n" +
    "I use an app called Sentinel to keep an eye on how much time I spend " +
    "around online content that isn't good for me. I chose you as someone I trust.\n\n" +
    "This week I went past the limit I set for myself three times, and Sentinel " +
    "suggested I let you know. It doesn't record what I was looking at, and this " +
    "message doesn't say.\n\n" +
    "You don't need to fix anything. A check-in (a text or a call) would mean a lot." +
    (user ? "\n\n" + user : "") + "\n\n" +
    "(If you are ever worried about someone's safety, you can call or text 988, " +
    "the U.S. Suicide & Crisis Lifeline.)"
  );
}

// Is the saved contact an email address or a phone number?
function contactKind(contact) {
  const c = String(contact || "").trim();
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(c)) return "email";
  if (/^[\d\s()+.\-]+$/.test(c) && c.replace(/\D/g, "").length >= 7) return "phone";
  return "";
}

// A link that opens the user's OWN email or texting app with the message
// already written. Sentinel never sends anything itself: the user reads the
// message and presses send. Returns null if there is no usable contact.
function buildSendLink(profile, thresholdMin) {
  profile = profile || {};
  const c = String(profile.confidantContact || "").trim();
  const kind = contactKind(c);
  const who = (profile.confidantName || "").trim() || "them";
  const body = encodeURIComponent(buildConfidantMessage(profile, thresholdMin));
  if (kind === "email") {
    return { kind, label: "Email " + who,
             href: "mailto:" + encodeURIComponent(c).replace(/%40/g, "@") + "?subject=" + encodeURIComponent("Checking in") + "&body=" + body };
  }
  if (kind === "phone") {
    return { kind, label: "Text " + who, href: "sms:" + c.replace(/[^\d+]/g, "") + "?&body=" + body };
  }
  return null;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    SYSTEM_MAX_THRESHOLD_MIN, DEFAULT_THRESHOLD_MIN, DEFAULT_IGNORED_SITES, normalizeHost,
    isIgnoredHost, getIgnoredSites, dayKey, weekStart,
    weekKey, weekDayKeys, formatDuration, clampThreshold, buildConfidantMessage, contactKind, buildSendLink,
  };
}
