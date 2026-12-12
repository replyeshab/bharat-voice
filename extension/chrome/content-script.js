(() => {
  const KEY = "__bharatVoiceVideoClock";
  const previous = window[KEY];
  if (previous?.stop) previous.stop();

  let intervalId = null;
  let selectedVideo = null;
  let timelineEpoch = 0;
  let lastCurrentSrc = "";

  function isVisible(video) {
    const rect = video.getBoundingClientRect();
    const style = window.getComputedStyle(video);
    return rect.width > 80 && rect.height > 45 &&
      style.display !== "none" && style.visibility !== "hidden" &&
      Number(style.opacity || 1) > 0;
  }

  function findVideo() {
    const videos = Array.from(document.querySelectorAll("video")).filter(isVisible);
    videos.sort((a, b) => {
      const ar = a.getBoundingClientRect();
      const br = b.getBoundingClientRect();
      return (br.width * br.height) - (ar.width * ar.height);
    });
    return videos[0] || null;
  }

  function sendClock() {
    const video = findVideo();
    if (!video) return;
    if (video !== selectedVideo) {
      selectedVideo = video;
      lastCurrentSrc = video.currentSrc || video.src || "";
      timelineEpoch += 1;
    }
    const currentSrc = video.currentSrc || video.src || "";
    if (currentSrc && lastCurrentSrc && currentSrc !== lastCurrentSrc) {
      timelineEpoch += 1;
    }
    lastCurrentSrc = currentSrc;

    const videoTime = Number(video.currentTime);
    const playbackRate = Number(video.playbackRate);
    if (!Number.isFinite(videoTime) || videoTime < 0 ||
        !Number.isFinite(playbackRate) || playbackRate <= 0) return;

    chrome.runtime.sendMessage({
      type: "VIDEO_CLOCK_SYNC",
      clock: {
        video_time_s: videoTime,
        playback_rate: playbackRate,
        paused: Boolean(video.paused || video.ended),
        timeline_epoch: timelineEpoch,
        observed_at_ms: Date.now(),
      },
    }).catch(() => {});
  }

  function onSeek() {
    timelineEpoch += 1;
    sendClock();
  }

  function start() {
    if (intervalId !== null) return;
    document.addEventListener("seeking", onSeek, true);
    document.addEventListener("loadedmetadata", sendClock, true);
    document.addEventListener("play", sendClock, true);
    document.addEventListener("playing", sendClock, true);
    document.addEventListener("pause", sendClock, true);
    document.addEventListener("ratechange", sendClock, true);
    document.addEventListener("seeked", sendClock, true);
    document.addEventListener("timeupdate", sendClock, true);
    document.addEventListener("waiting", sendClock, true);
    document.addEventListener("ended", sendClock, true);
    intervalId = window.setInterval(sendClock, 400);
    sendClock();
  }

  function onRuntimeMessage(message) {
    if (message?.type === "STOP_VIDEO_CLOCK") stop();
  }

  function stop() {
    if (intervalId !== null) window.clearInterval(intervalId);
    intervalId = null;
    document.removeEventListener("seeking", onSeek, true);
    document.removeEventListener("loadedmetadata", sendClock, true);
    document.removeEventListener("play", sendClock, true);
    document.removeEventListener("playing", sendClock, true);
    document.removeEventListener("pause", sendClock, true);
    document.removeEventListener("ratechange", sendClock, true);
    document.removeEventListener("seeked", sendClock, true);
    document.removeEventListener("timeupdate", sendClock, true);
    document.removeEventListener("waiting", sendClock, true);
    document.removeEventListener("ended", sendClock, true);
    chrome.runtime.onMessage.removeListener(onRuntimeMessage);
  }

  window[KEY] = { stop };
  chrome.runtime.onMessage.addListener(onRuntimeMessage);
  start();
})();
