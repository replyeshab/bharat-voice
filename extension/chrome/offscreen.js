let stream = null;
let audioContext = null;
let audioSocket = null;
let sourceNode = null;
let workletNode = null;
let nextPlaybackAt = 0;
let captureActive = false;
let streamReady = false;
let pendingFrames = [];
let audioSamplesSent = 0;
let visualConsent = false;
let frameTimer = null;
let latestMediaClock = null;
let visualFrameIndex = 0;
let tabVideoElement = null;

function report(message, state = "idle") {
  chrome.runtime.sendMessage({
    type: "OFFSCREEN_STATUS",
    target: "bharatvoice-worker",
    message,
    state,
  }).catch(() => {});
}

function reportTranscript(text) {
  chrome.runtime.sendMessage({
    type: "OFFSCREEN_TRANSCRIPT",
    target: "bharatvoice-worker",
    text,
  }).catch(() => {});
}

function base64ToArrayBuffer(encoded) {
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes.buffer;
}

function sendAudioFrame(frame) {
  if (!audioSocket || audioSocket.readyState !== WebSocket.OPEN) return false;
  audioSocket.send(frame);
  audioSamplesSent += frame.byteLength / 2; // mono PCM16: two bytes per sample.
  return true;
}

async function captureVisualFrame() {
  if (!visualConsent || !captureActive || !streamReady || !audioSocket || audioSocket.readyState !== WebSocket.OPEN) return;
  if (!tabVideoElement || !tabVideoElement.videoWidth || !tabVideoElement.videoHeight || !latestMediaClock) return;
  if (Date.now() - latestMediaClock.observed_at_ms > 2500) return;
  const bounds = latestMediaClock.video_rect;
  if (!bounds) return;

  try {
    const sourceX = Math.max(0, Math.min(tabVideoElement.videoWidth, Math.round(bounds.x * tabVideoElement.videoWidth)));
    const sourceY = Math.max(0, Math.min(tabVideoElement.videoHeight, Math.round(bounds.y * tabVideoElement.videoHeight)));
    const sourceWidth = Math.max(0, Math.min(
      tabVideoElement.videoWidth - sourceX,
      Math.round(bounds.width * tabVideoElement.videoWidth),
    ));
    const sourceHeight = Math.max(0, Math.min(
      tabVideoElement.videoHeight - sourceY,
      Math.round(bounds.height * tabVideoElement.videoHeight),
    ));
    if (sourceWidth < 32 || sourceHeight < 32) return;
    const scale = Math.min(1, 1024 / sourceWidth, 1024 / sourceHeight);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(sourceWidth * scale));
    canvas.height = Math.max(1, Math.round(sourceHeight * scale));
    const context = canvas.getContext("2d", { alpha: false });
    if (!context) return;
    context.drawImage(
      tabVideoElement,
      sourceX,
      sourceY,
      sourceWidth,
      sourceHeight,
      0,
      0,
      canvas.width,
      canvas.height,
    );
    const encoded = canvas.toDataURL("image/jpeg", 0.66).split(",", 2)[1] || "";
    if (!encoded || encoded.length > 350_000) {
      report("A video frame was too large to analyse and was skipped.", "active");
      return;
    }
    const ageSeconds = Math.max(0, Math.min(2.5, (Date.now() - latestMediaClock.observed_at_ms) / 1000));
    const estimatedVideoTime = latestMediaClock.paused
      ? latestMediaClock.video_time_s
      : latestMediaClock.video_time_s + ageSeconds * latestMediaClock.playback_rate;
    audioSocket.send(JSON.stringify({
      type: "video_frame",
      frame_index: visualFrameIndex++,
      video_time_s: estimatedVideoTime,
      timeline_epoch: latestMediaClock.timeline_epoch,
      image_base64: encoded,
    }));
  } catch {
    // Protected/tainted or unavailable capture surfaces must not stop audio translation.
    report("This player did not allow a visual frame to be captured. Audio translation is continuing.", "active");
  }
}

function sendMediaClock(clock) {
  if (!captureActive || !streamReady || !audioSocket || audioSocket.readyState !== WebSocket.OPEN) return;
  if (!clock || typeof clock !== "object") return;
  const videoTime = Number(clock.video_time_s);
  const observedAt = Number(clock.observed_at_ms);
  const playbackRate = Number(clock.playback_rate);
  const epoch = Number(clock.timeline_epoch);
  if (
    !Number.isFinite(videoTime) || videoTime < 0 ||
    !Number.isFinite(observedAt) ||
    !Number.isFinite(playbackRate) || playbackRate <= 0 ||
    !Number.isInteger(epoch) || epoch < 0 ||
    typeof clock.paused !== "boolean"
  ) return;

  const rect = clock.video_rect && typeof clock.video_rect === "object"
    ? clock.video_rect
    : null;
  const normalizedRect = rect && [
    Number(rect.x),
    Number(rect.y),
    Number(rect.width),
    Number(rect.height),
  ].every(Number.isFinite) &&
    Number(rect.x) >= 0 &&
    Number(rect.y) >= 0 &&
    Number(rect.width) > 0 &&
    Number(rect.height) > 0 &&
    Number(rect.x) + Number(rect.width) <= 1.01 &&
    Number(rect.y) + Number(rect.height) <= 1.01
    ? {
        x: Number(rect.x),
        y: Number(rect.y),
        width: Number(rect.width),
        height: Number(rect.height),
      }
    : null;

  latestMediaClock = {
    video_time_s: videoTime,
    playback_rate: playbackRate,
    paused: clock.paused,
    timeline_epoch: epoch,
    observed_at_ms: observedAt,
    video_rect: normalizedRect,
  };

  // Offset the asynchronously delivered player sample by its estimated age.
  const messageAgeSeconds = Math.max(0, Math.min(1.5, (Date.now() - observedAt) / 1000));
  const audioOffsetSeconds = Math.max(0, audioSamplesSent / 16000 - messageAgeSeconds);
  audioSocket.send(JSON.stringify({
    type: "media_clock",
    audio_offset_s: audioOffsetSeconds,
    video_time_s: videoTime,
    playback_rate: playbackRate,
    paused: clock.paused,
    timeline_epoch: epoch,
  }));
}

async function playTranslatedWav(encoded) {
  if (!audioContext || !captureActive) return;
  const wav = base64ToArrayBuffer(encoded);
  const audioBuffer = await audioContext.decodeAudioData(wav.slice(0));
  const playback = audioContext.createBufferSource();
  playback.buffer = audioBuffer;
  playback.connect(audioContext.destination);
  const startAt = Math.max(audioContext.currentTime + 0.06, nextPlaybackAt);
  playback.start(startAt);
  nextPlaybackAt = startAt + audioBuffer.duration;
  if (nextPlaybackAt - audioContext.currentTime > 8) {
    report("Translation audio is falling behind. Pause the video briefly to let playback catch up.", "active");
  }
}

async function stopCapture(reason = "Translation stopped.", state = "stopped") {
  captureActive = false;
  streamReady = false;
  pendingFrames = [];
  if (frameTimer !== null) window.clearInterval(frameTimer);
  frameTimer = null;
  latestMediaClock = null;
  if (tabVideoElement) {
    try { tabVideoElement.pause(); tabVideoElement.srcObject = null; } catch {}
    tabVideoElement = null;
  }
  if (audioSocket && audioSocket.readyState === WebSocket.OPEN) {
    try { audioSocket.send(JSON.stringify({ type: "stop" })); } catch {}
  }
  if (audioSocket) {
    try { audioSocket.close(1000, "User stopped translation"); } catch {}
    audioSocket = null;
  }
  if (workletNode) {
    workletNode.port.onmessage = null;
    workletNode.disconnect();
    workletNode = null;
  }
  if (sourceNode) {
    sourceNode.disconnect();
    sourceNode = null;
  }
  if (stream) {
    for (const track of stream.getTracks()) track.stop();
    stream = null;
  }
  if (audioContext) {
    try { await audioContext.close(); } catch {}
    audioContext = null;
  }
  nextPlaybackAt = 0;
  audioSamplesSent = 0;
  visualConsent = false;
  visualFrameIndex = 0;
  report(reason, state);
}

async function startCapture({ streamId, backendUrl, token, targetLanguage, sourceTitle, audioConsent, visualConsent: requestedVisualConsent }) {
  await stopCapture("Restarting the audio engine.", "idle");
  report("Connecting to the selected video tab…");
  try {
    visualConsent = requestedVisualConsent === true;
    const audioConstraints = {
      audio: {
        mandatory: {
          chromeMediaSource: "tab",
          chromeMediaSourceId: streamId,
        },
      },
      video: false,
    };
    if (visualConsent) {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          ...audioConstraints,
          video: {
            mandatory: {
              chromeMediaSource: "tab",
              chromeMediaSourceId: streamId,
            },
          },
        });
      } catch {
        visualConsent = false;
        report("Visual capture is unavailable for this tab. Continuing with audio-only translation.", "active");
        stream = await navigator.mediaDevices.getUserMedia(audioConstraints);
      }
    } else {
      stream = await navigator.mediaDevices.getUserMedia(audioConstraints);
    }

    if (visualConsent && stream.getVideoTracks().length) {
      tabVideoElement = document.getElementById("tab-video");
      if (tabVideoElement) {
        tabVideoElement.srcObject = new MediaStream(stream.getVideoTracks());
        await tabVideoElement.play().catch(() => {});
      }
      if (!tabVideoElement) visualConsent = false;
    } else {
      visualConsent = false;
    }


    try {
      audioContext = new AudioContext({ sampleRate: 16000 });
    } catch {
      audioContext = new AudioContext();
    }
    await audioContext.audioWorklet.addModule(chrome.runtime.getURL("audio-processor.js"));
    sourceNode = audioContext.createMediaStreamSource(stream);
    workletNode = new AudioWorkletNode(audioContext, "bharatvoice-pcm16", {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1],
    });
    // The worklet outputs silence. We intentionally do not route the captured
    // original speech to the speakers; only translated audio is played below.
    sourceNode.connect(workletNode);
    workletNode.connect(audioContext.destination);
    await audioContext.resume();
    captureActive = true;
    streamReady = false;
    pendingFrames = [];
    audioSamplesSent = 0;

    const socketUrl = backendUrl.replace(/\/+$/, "") + "/api/v1/ai/live-translation";
    audioSocket = new WebSocket(socketUrl, ["bv-live-v1", "bv-token." + token]);

    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("The live translation connection timed out.")), 15000);
      audioSocket.addEventListener("open", () => {
        clearTimeout(timeout);
        resolve();
      }, { once: true });
      audioSocket.addEventListener("error", () => {
        clearTimeout(timeout);
        reject(new Error("Could not connect to the BharatVoice live translation server."));
      }, { once: true });
    });

    audioSocket.send(JSON.stringify({
      type: "config",
      source_language: "auto",
      target_language: targetLanguage,
      source_title: String(sourceTitle || "Video lesson").slice(0, 255),
      audio_consent: audioConsent === true,
      visual_consent: visualConsent,
    }));

    audioSocket.addEventListener("message", async (event) => {
      let message;
      try { message = JSON.parse(event.data); } catch { return; }
      if (message.type === "ready") {
        streamReady = true;
        while (pendingFrames.length && audioSocket && audioSocket.readyState === WebSocket.OPEN) {
          sendAudioFrame(pendingFrames.shift());
        }
        if (visualConsent && tabVideoElement && frameTimer === null) {
          frameTimer = window.setInterval(() => void captureVisualFrame(), 30000);
        }
        report(message.message || "Live translation is active.", "active");
      } else if (message.type === "transcript.partial") {
        reportTranscript("Listening: " + (message.text || ""));
      } else if (message.type === "translation.final") {
        const original = String(message.source_text || "").trim();
        const translated = String(message.translated_text || "").trim();
        reportTranscript(original
          ? "Original: " + original + "\nVoice-over: " + translated
          : translated);
        try {
          await playTranslatedWav(message.audio_wav);
        } catch {
          report("A translated audio segment could not be decoded. Continuing with the next segment.", "active");
        }
      } else if (message.type === "translation.error" || message.type === "provider.error") {
        report(message.message || "A speech service error occurred.", "error");
      } else if (message.type === "translation.warning" || message.type === "error") {
        report(message.message || "Translation warning.", "error");
      } else if (message.type === "session.ended") {
        await stopCapture("The live translation stream has ended.");
      }
    });

    audioSocket.addEventListener("close", () => {
      if (captureActive) void stopCapture("The connection closed. Original tab audio has been restored.");
    });

    workletNode.port.onmessage = (event) => {
      if (!captureActive || !audioSocket || audioSocket.readyState !== WebSocket.OPEN) return;
      const frame = event.data.buffer;
      if (!streamReady) {
        if (pendingFrames.length >= 25) {
          void stopCapture("The translation server did not become ready in time. Original audio has been restored.", "error");
          return;
        }
        pendingFrames.push(frame);
        return;
      }
      if (audioSocket.bufferedAmount > 1_000_000) {
        void stopCapture("Network backpressure became too high. Translation stopped to avoid silently dropping audio.", "error");
        return;
      }
      sendAudioFrame(frame);
    };
  } catch (error) {
    await stopCapture(error instanceof Error ? error.message : "Could not start tab audio capture.", "error");
    throw error;
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.target !== "bharatvoice-offscreen") return false;

  if (message.type === "OFFSCREEN_START") {
    startCapture(message)
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || "Could not start the live translation engine." }));
    return true;
  }

  if (message.type === "OFFSCREEN_MEDIA_CLOCK") {
    sendMediaClock(message.clock);
    return false;
  }

  if (message.type === "OFFSCREEN_STOP") {
    stopCapture()
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || "Could not stop the audio engine." }));
    return true;
  }
  return false;
});
