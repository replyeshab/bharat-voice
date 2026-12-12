let activeTabId = null;

async function getActiveTabId() {
  if (Number.isInteger(activeTabId)) return activeTabId;
  const stored = await chrome.storage.session.get("activeTabId");
  activeTabId = Number.isInteger(stored.activeTabId) ? stored.activeTabId : null;
  return activeTabId;
}

async function setActiveTabId(tabId) {
  activeTabId = Number.isInteger(tabId) ? tabId : null;
  if (activeTabId === null) {
    await chrome.storage.session.remove("activeTabId");
  } else {
    await chrome.storage.session.set({ activeTabId });
  }
}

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

async function stopClockInTab(tabId) {
  if (!Number.isInteger(tabId)) return;
  try {
    await chrome.tabs.sendMessage(tabId, { type: "STOP_VIDEO_CLOCK" });
  } catch {
    // The tab may have closed or the injected content script may be unavailable.
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.target === "bharatvoice-offscreen") return false;

  if (message.type === "VIDEO_CLOCK_SYNC") {
    getActiveTabId()
      .then((tabId) => {
        if (tabId === null || sender.tab?.id !== tabId || !message.clock) {
          sendResponse({ ok: false });
          return;
        }
        return sendToOffscreen({ type: "OFFSCREEN_MEDIA_CLOCK", clock: message.clock })
          .then(() => sendResponse({ ok: true }));
      })
      .catch(() => sendResponse({ ok: false }));
    return true;
  }

  if (message.type === "START_LIVE_TRANSLATION") {
    (async () => {
      await setActiveTabId(message.tabId);
      await chrome.scripting.executeScript({
        target: { tabId: message.tabId },
        files: ["content-script.js"],
      }).catch(() => null);
      const result = await sendToOffscreen({
        type: "OFFSCREEN_START",
        streamId: message.streamId,
        backendUrl: message.backendUrl,
        token: message.token,
        targetLanguage: message.targetLanguage,
        sourceTitle: message.sourceTitle,
        audioConsent: message.audioConsent === true,
        visualConsent: message.visualConsent === true,
      });
      sendResponse(result || { ok: true });
    })().catch((error) => sendResponse({
      ok: false,
      error: error.message || "Offscreen capture could not start.",
    }));
    return true;
  }

  if (message.type === "STOP_LIVE_TRANSLATION") {
    (async () => {
      const stoppingTabId = await getActiveTabId();
      const result = await sendToOffscreen({ type: "OFFSCREEN_STOP" });
      await stopClockInTab(stoppingTabId);
      await setActiveTabId(null);
      sendResponse(result || { ok: true });
    })().catch((error) => sendResponse({
      ok: false,
      error: error.message || "Could not stop capture.",
    }));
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
      getActiveTabId()
        .then(async (tabId) => {
          await stopClockInTab(tabId);
          await setActiveTabId(null);
          await chrome.storage.session.set({ liveActive: false });
          await chrome.offscreen.closeDocument().catch(() => {});
        })
        .catch(() => {});
    }
    return false;
  }

  return false;
});

chrome.tabs.onRemoved.addListener((tabId) => {
  getActiveTabId()
    .then(async (active) => {
      if (tabId !== active) return;
      await sendToOffscreen({ type: "OFFSCREEN_STOP" }).catch(() => {});
      await setActiveTabId(null);
    })
    .catch(() => {});
});
