const BRIDGE_URL = "http://127.0.0.1:47391";

async function checkBridge() {
  const badge = document.getElementById("statusBadge");
  try {
    const resp = await fetch(`${BRIDGE_URL}/ping`, { signal: AbortSignal.timeout(2000), cache: "no-store", redirect: "error" });
    const data = await resp.json();
    if (resp.ok && data.app === "XiphLoad" && data.status === "ok") {
      badge.textContent = "Connected";
      badge.className = "badge ok";
      return true;
    }
  } catch {
    // App not running
  }
  badge.textContent = "App Offline";
  badge.className = "badge off";
  return false;
}

async function initPopup() {
  const toggle = document.getElementById("interceptToggle");
  const btn = document.getElementById("downloadPageBtn");
  const hint = document.getElementById("hintText");

  const { enabled = true } = await chrome.storage.local.get("enabled");
  toggle.checked = Boolean(enabled);

  toggle.addEventListener("change", async () => {
    await chrome.storage.local.set({ enabled: toggle.checked });
  });

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    hint.textContent = "Sending link…";
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!/^https?:\/\//i.test(tab?.url)) {
        hint.textContent = "Open an HTTP or HTTPS page first.";
        return;
      }
      const res = await chrome.runtime.sendMessage({ type: "SEND_URL", url: tab.url });
      hint.textContent = res?.ok ? "Confirm the download in XiphLoad." : res?.error || "Could not send link.";
    } catch {
      hint.textContent = "Reopen the extension and try again.";
    } finally {
      btn.disabled = false;
      await checkBridge();
    }
  });

  await checkBridge();
}

initPopup();
