const BRIDGE_URL = "http://127.0.0.1:47391";

async function isInterceptionEnabled() {
  const { enabled = true } = await chrome.storage.local.get("enabled");
  return Boolean(enabled);
}

async function flashBadge(text, color) {
  try {
    await chrome.action.setBadgeBackgroundColor({ color });
    await chrome.action.setBadgeText({ text });
    setTimeout(async () => {
      try {
        await chrome.action.setBadgeText({ text: "" });
      } catch {
        // Ignore if worker sleeps
      }
    }, 2000);
  } catch {
    // Ignore badge errors
  }
}

async function sendToDownloadManager(url, filename = "") {
  if (typeof url !== "string" || !/^https?:\/\//i.test(url) || !URL.canParse(url)) {
    return { ok: false, error: "Choose an HTTP or HTTPS link." };
  }
  try {
    const resp = await fetch(`${BRIDGE_URL}/download`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, filename: String(filename).split(/[\\/]/).pop() }),
      signal: AbortSignal.timeout(4000),
      redirect: "error",
    });
    const data = await resp.json();
    if (resp.ok && data.status === "accepted" && data.url === url) return { ok: true };
    return { ok: false, error: "XiphLoad did not accept this link." };
  } catch {
    return { ok: false, error: "Open XiphLoad and try again." };
  }
}

chrome.runtime.onInstalled.addListener(async () => {
  const { enabled } = await chrome.storage.local.get("enabled");
  if (enabled === undefined) {
    await chrome.storage.local.set({ enabled: true });
  }

  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "dm-download-target",
      title: "Download with XiphLoad",
      contexts: ["link", "video", "audio", "image", "page"],
    });
  });
});

chrome.contextMenus.onClicked.addListener(async (info) => {
  if (info.menuItemId !== "dm-download-target") return;
  const targetUrl = info.linkUrl || info.srcUrl || info.pageUrl;
  if (!targetUrl || !targetUrl.startsWith("http")) return;

  const res = await sendToDownloadManager(targetUrl);
  await flashBadge(res.ok ? "XL" : "OFF", res.ok ? "#00f0ff" : "#ef4444");
});

chrome.downloads.onCreated.addListener(async (item) => {
  if (item.paused || item.incognito || item.state !== "in_progress") return;
  const url = item.finalUrl || item.url;
  if (!/^https?:\/\//i.test(url) || !(await isInterceptionEnabled())) return;
  try {
    await chrome.downloads.pause(item.id);
  } catch {
    return; // Already completed, cancelled or not pausable.
  }

  const res = await sendToDownloadManager(url, item.filename);
  if (res.ok) {
    try {
      await chrome.downloads.cancel(item.id);
    } catch {
      await chrome.downloads.resume(item.id).catch(() => {});
      return;
    }
    await chrome.downloads.erase({ id: item.id }).catch(() => {});
    await flashBadge("XL", "#00f0ff");
  } else {
    await chrome.downloads.resume(item.id).catch(() => {});
    await flashBadge("OFF", "#ef4444");
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type !== "SEND_URL") return false;
  (async () => {
      const res = await sendToDownloadManager(message.url, message.filename || "");
      await flashBadge(res.ok ? "XL" : "OFF", res.ok ? "#00f0ff" : "#ef4444");
      sendResponse(res);
  })();
  return true;
});
