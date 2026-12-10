// options.js -- the setup / settings page.
const $ = (id) => document.getElementById(id);

async function load() {
  const { settings = {}, profile = {} } = await chrome.storage.local.get(["settings", "profile"]);
  $("userName").value = profile.userName || "";
  $("threshold").value = clampThreshold(settings.weeklyThresholdMinutes);
  $("confidantName").value = profile.confidantName || "";
  $("confidantContact").value = profile.confidantContact || "";
  $("confidantConsent").checked = !!profile.confidantConsent;
  $("showIndicator").checked = settings.showIndicator !== false;
  $("softenFlagged").checked = !!settings.softenFlagged;
  $("ignored").value = getIgnoredSites(settings).join("\n");
  updatePreview();
}

function currentProfile() {
  return {
    userName: $("userName").value.trim(),
    confidantName: $("confidantName").value.trim(),
    confidantContact: $("confidantContact").value.trim(),
    confidantConsent: $("confidantConsent").checked,
  };
}

function updatePreview() {
  $("preview").textContent = buildConfidantMessage(currentProfile(), clampThreshold($("threshold").value));
}

["userName", "confidantName", "threshold"].forEach((id) =>
  $(id).addEventListener("input", updatePreview));

$("save").addEventListener("click", async () => {
  const { settings = {} } = await chrome.storage.local.get(["settings"]);
  settings.weeklyThresholdMinutes = clampThreshold($("threshold").value);
  settings.showIndicator = $("showIndicator").checked;
  settings.softenFlagged = $("softenFlagged").checked;
  settings.ignoredSites = [...new Set($("ignored").value.split("\n").map(normalizeHost).filter(Boolean))];
  await chrome.storage.local.set({ settings, profile: currentProfile() });
  $("ignored").value = settings.ignoredSites.join("\n");
  $("threshold").value = settings.weeklyThresholdMinutes;
  $("saved").textContent = "Saved \u2713";
  setTimeout(() => ($("saved").textContent = ""), 2500);
});

$("resetIgnored").addEventListener("click", () => {
  $("ignored").value = DEFAULT_IGNORED_SITES.join("\n");
});

$("wipe").addEventListener("click", async () => {
  if (!confirm("Delete all Sentinel data on this computer? This cannot be undone.")) return;
  await chrome.storage.local.clear();
  await chrome.storage.session.clear();
  await chrome.storage.local.set({ settings: { weeklyThresholdMinutes: DEFAULT_THRESHOLD_MIN, showIndicator: true, ignoredSites: DEFAULT_IGNORED_SITES.slice() }, profile: {} });
  $("wipeStatus").textContent = "All data deleted.";
  load();
});

load();
