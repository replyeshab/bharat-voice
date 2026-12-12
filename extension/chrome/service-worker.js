let activeTabId = null;
let offscreenReady = false;

async function ensureOffscreenDocument() {
  if (await chrome.offscreen.hasDocument()) return;
  await chrome.offscreen.createDocument({
    url: "offscreen.html",
    reasons: ["USER_MEDIA", "AUDIO_PLAYBACK"],
    justification: "Capture the user-selected tab's audio and play translated speech back to the user.",
  });
}

async function sendToOffscreen(message) {
  await ensureOffscreenDocument();
  return chrome.runtime.sendMessage({ ...message, target: "bharatvoice-offscreen" });
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.target === "bharatvoice-offscreen") return false;

  if (message.type === "START_LIVE_TRANSLATION") {
    activeTabId = message.tabId;
    sendToOffscreen({
      type: "OFFSCREEN_START",
      streamId: message.streamId,
      backendUrl: message.backendUrl,
      token: message.token,
      targetLanguage: message.targetLanguage,
      sourceTitle: message.sourceTitle,
      audioConsent: message.audioConsent === true,
    }).then((result) => sendResponse(result || { ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || "Offscreen capture could not start." }));
    return true;
  }

  if (message.type === "STOP_LIVE_TRANSLATION") {
    sendToOffscreen({ type: "OFFSCREEN_STOP" })
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || "Could not stop capture." }));
    return true;
  }

  if (message.type === "OFFSCREEN_STATUS" || message.type === "OFFSCREEN_TRANSCRIPT") {
    const outgoing = {
      type: message.type === "OFFSCREEN_TRANSCRIPT" ? "LIVE_TRANSCRIPT" : "LIVE_STATUS",
      message: message.message,
      text: message.text,
      state: message.state,
    };
    chrome.runtime.sendMessage(outgoing).catch(() => {});
    if (message.state === "stopped" || message.state === "error") {
      activeTabId = null;
      chrome.storage.session.set({ liveActive: false }).catch(() => {});
      chrome.offscreen.closeDocument().catch(() => {});
    }
    return false;
  }
  return false;
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId !== activeTabId) return;
  sendToOffscreen({ type: "OFFSCREEN_STOP" }).catch(() => {});
  activeTabId = null;
});

