(() => {
  if (window.__bharatVoiceClockAttached) return;
  window.__bharatVoiceClockAttached = true;

  let active = true;
  let selectedVideo = null;
  let timelineEpoch = 0;
  let lastCurrentSrc = "";
  let observer = null;
  let intervalId = null;
  let attachedEvents = [];

  function findPrimaryVideo() {
    const videos = Array.from(document.querySelectorAll("video"));
    let best = null;
    let bestArea = 0;
    for (const video of videos) {
      const rect = video.getBoundingClientRect();
      const style = window.getComputedStyle(video);
      if (
        rect.width <= 0 ||
        rect.height <= 0 ||
        style.display === "none" ||
        style.visibility === "hidden" ||
        Number(style.opacity) === 0
      ) continue;
      const area = rect.width * rect.height;
      if (area > bestArea) {
        best = video;
        bestArea = area;
      }
    }
    return best;
  }

  function sendClock(discontinuity = false) {
    if (!active) return;
    const video = findPrimaryVideo();
    if (!video) return;
    if (video !== selectedVideo) {
      detachSelectedVideo();
      selectedVideo = video;
      lastCurrentSrc = video.currentSrc || video.src || "";
      timelineEpoch += 1;
      attachSelectedVideo(video);
      discontinuity = true;
    }
    const currentSrc = video.currentSrc || video.src || "";
    if (currentSrc && lastCurrentSrc && currentSrc !== lastCurrentSrc) {
      timelineEpoch += 1;
      discontinuity = true;
    }
    lastCurrentSrc = currentSrc;
    if (!Number.isFinite(video.currentTime) || video.currentTime < 0) return;
    const rect = video.getBoundingClientRect();
    const viewportWidth = Math.max(1, window.innerWidth);
    const viewportHeight = Math.max(1, window.innerHeight);
    const clippedLeft = Math.max(0, Math.min(viewportWidth, rect.left));
    const clippedTop = Math.max(0, Math.min(viewportHeight, rect.top));
    const clippedRight = Math.max(0, Math.min(viewportWidth, rect.right));
    const clippedBottom = Math.max(0, Math.min(viewportHeight, rect.bottom));
    const videoRect = {
      x: clippedLeft / viewportWidth,
      y: clippedTop / viewportHeight,
      width: Math.max(0, clippedRight - clippedLeft) / viewportWidth,
      height: Math.max(0, clippedBottom - clippedTop) / viewportHeight,
    };

    chrome.runtime.sendMessage({
      type: "VIDEO_CLOCK_SYNC",
      clock: {
        video_time_s: video.currentTime,
        video_rect: videoRect,
        playback_rate: Number.isFinite(video.playbackRate) && video.playbackRate > 0
          ? video.playbackRate
          : 1,
        paused: video.paused,
        timeline_epoch: timelineEpoch,
        observed_at_ms: Date.now(),
        discontinuity,
      },
    }).catch(() => {});
  }

  function onVideoEvent(event) {
    if (event.type === "seeking") timelineEpoch += 1;
    sendClock(event.type === "seeking" || event.type === "seeked");
  }

  function attachSelectedVideo(video) {
    const events = [
      "loadedmetadata",
      "play",
      "playing",
      "pause",
      "timeupdate",
      "seeking",
      "seeked",
      "ratechange",
      "waiting",
      "ended",
    ];
    for (const eventName of events) {
      video.addEventListener(eventName, onVideoEvent);
      attachedEvents.push([video, eventName]);
    }
  }

  function detachSelectedVideo() {
    for (const [video, eventName] of attachedEvents) {
      video.removeEventListener(eventName, onVideoEvent);
    }
    attachedEvents = [];
  }

  function onRuntimeMessage(message) {
    if (message?.type === "STOP_VIDEO_CLOCK") stop();
  }

  function stop() {
    if (!active) return;
    active = false;
    if (intervalId !== null) window.clearInterval(intervalId);
    if (observer) observer.disconnect();
    detachSelectedVideo();
    selectedVideo = null;
    lastCurrentSrc = "";
    chrome.runtime.onMessage.removeListener(onRuntimeMessage);
    window.__bharatVoiceClockAttached = false;
  }

  chrome.runtime.onMessage.addListener(onRuntimeMessage);

  observer = new MutationObserver(() => sendClock(true));
  observer.observe(document.documentElement, { childList: true, subtree: true });
  intervalId = window.setInterval(() => sendClock(false), 400);
  sendClock(true);
})();
