const DEFAULT_BACKEND = "https://bharat-voice.onrender.com";

const backendInput = document.getElementById("backend-url");
const tokenInput = document.getElementById("extension-token");
const targetSelect = document.getElementById("target-language");
const consentInput = document.getElementById("audio-consent");
const visualConsentInput = document.getElementById("visual-consent");
const startButton = document.getElementById("start");
const stopButton = document.getElementById("stop");
const statusElement = document.getElementById("status");
const titleElement = document.getElementById("tab-title");
const platformElement = document.getElementById("tab-platform");
const guidanceElement = document.getElementById("tab-guidance");
const transcriptElement = document.getElementById("transcript");
let activeTabId = null;
let activeTabTitle = "";

function setStatus(message, state = "idle") {
  statusElement.textContent = message;
  statusElement.dataset.state = state;
}

async function restoreSettings() {
  const [local, session] = await Promise.all([
    chrome.storage.local.get(["backendUrl", "targetLanguage"]),
    chrome.storage.session.get(["extensionToken", "liveActive"]),
  ]);
  backendInput.value = local.backendUrl || DEFAULT_BACKEND;
  targetSelect.value = local.targetLanguage || "bn";
  tokenInput.value = session.extensionToken || "";
  if (session.liveActive) {
    startButton.disabled = true;
    stopButton.disabled = false;
    setStatus("Translation is running in the captured tab. You can close this popup.", "active");
  }
}

async function showActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  activeTabId = tab?.id ?? null;
  activeTabTitle = (tab?.title || "Current video tab").slice(0, 255);
  titleElement.textContent = activeTabTitle;
  let hostname = "";
  try {
    hostname = tab?.url ? new URL(tab.url).hostname.toLowerCase() : "";
  } catch {
    hostname = "";
  }
  const isYouTube = hostname === "youtube.com" || hostname.endsWith(".youtube.com");

  if (platformElement) {
    platformElement.textContent = isYouTube ? "YOUTUBE DETECTED" : "VIDEO TAB";
    platformElement.dataset.kind = isYouTube ? "youtube" : "other";
  }
  if (guidanceElement) {
    guidanceElement.textContent = isYouTube
      ? "YouTube is ready for live voice-over. Play a lecture, choose your language and start. The original speech is muted while translated segments play."
      : "Open a YouTube lecture or another supported video tab. Tab audio capture is experimental on restricted or DRM-protected players.";
  }

  if (!tab?.id || !tab.url || !/^https?:/i.test(tab.url)) {
    startButton.disabled = true;
    setStatus("Open a video on a normal HTTPS/HTTP tab to begin.");
  }
  return tab;
}

async function requestBackendPermission(backendUrl) {
  let parsed;
  try {
    parsed = new URL(backendUrl);
  } catch {
    throw new Error("Enter a valid backend URL.");
  }
  if (!["https:", "http:"].includes(parsed.protocol)) {
    throw new Error("The backend URL must use HTTPS (HTTP is allowed only for local development).");
  }
  if (parsed.protocol === "http:" && !["localhost", "127.0.0.1"].includes(parsed.hostname)) {
    throw new Error("Use HTTPS for non-local backend servers.");
  }
  const origin = parsed.origin + "/*";
  // Call request synchronously from the click handler to retain user activation.
  const permissionPromise = chrome.permissions.request({ origins: [origin] });
  const granted = await permissionPromise;
  if (!granted) throw new Error("Permission to connect to the BharatVoice server was not granted.");
  return parsed.origin.replace(/^http:/, "ws:").replace(/^https:/, "wss:");
}

startButton.addEventListener("click", async () => {
  startButton.disabled = true;
  setStatus("Preparing tab audio capture…");
  try {
    const backendUrl = backendInput.value.trim().replace(/\/+$/, "");
    const token = tokenInput.value.trim();
    if (!token) throw new Error("Generate a temporary browser-extension token in BharatVoice Settings and paste it here.");
    if (!consentInput.checked) throw new Error("Please consent to sending this tab's audio for live processing.");

    if (!activeTabId) throw new Error("Could not identify the active tab.");
    // Start both permission-sensitive requests before yielding to the event loop.
    const capturePromise = chrome.tabCapture.getMediaStreamId({ targetTabId: activeTabId });
    const backendPermissionPromise = requestBackendPermission(backendUrl);

    const [streamId, wsOrigin] = await Promise.all([capturePromise, backendPermissionPromise]);
    await chrome.storage.local.set({
      backendUrl,
      targetLanguage: targetSelect.value,
    });
    await chrome.storage.session.set({ extensionToken: token });
    const response = await chrome.runtime.sendMessage({
      type: "START_LIVE_TRANSLATION",
      streamId,
      backendUrl: wsOrigin,
      token,
      targetLanguage: targetSelect.value,
      tabId: activeTabId,
      sourceTitle: activeTabTitle,
      audioConsent: true,
      visualConsent: visualConsentInput?.checked === true,
    });
    if (!response?.ok) throw new Error(response?.error || "Could not start the live translation session.");
    await chrome.storage.session.set({ liveActive: true });
    stopButton.disabled = false;
    setStatus(
      visualConsentInput?.checked
        ? "Live voice-over and sampled visual analysis are active. Frames are analysed periodically; you can close this popup."
        : "Live voice-over is active. Keep the video playing; translated speech will play as segments arrive. You can close this popup.",
      "active",
    );
  } catch (error) {
    startButton.disabled = false;
    setStatus(error instanceof Error ? error.message : "Could not start live translation.", "error");
  }
});

stopButton.addEventListener("click", async () => {
  stopButton.disabled = true;
  try {
    await chrome.runtime.sendMessage({ type: "STOP_LIVE_TRANSLATION" });
    await chrome.storage.session.set({ liveActive: false });
    startButton.disabled = false;
    setStatus("Stopped. Original tab audio should be restored.");
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "Could not stop the translation session.", "error");
    stopButton.disabled = false;
  }
});

chrome.runtime.onMessage.addListener((message) => {
  if (message.type === "LIVE_STATUS") {
    setStatus(message.message, message.state || "idle");
    if (message.state === "stopped" || message.state === "error") {
      startButton.disabled = false;
      stopButton.disabled = true;
      void chrome.storage.session.set({ liveActive: false });
    }
  } else if (message.type === "LIVE_TRANSCRIPT") {
    transcriptElement.textContent = message.text || "";
  }
});

void restoreSettings();
void showActiveTab();
