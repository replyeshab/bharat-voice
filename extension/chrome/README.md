# BharatVoice Live Chrome Extension

Listen to spoken video lessons in a selected Indian language while the video plays. The extension captures audio from the tab you explicitly choose, streams it to the BharatVoice live-translation endpoint, and plays translated speech through your browser speakers.

## Current experience

- YouTube and other regular HTTPS video tabs can be selected from the Chrome extension popup.
- Original tab speech is muted while voice-over is active; translated speech is played in segments.
- The popup can be closed after the session starts. Audio capture continues in the offscreen document.
- Stop the session to release tab capture and restore original tab audio.
- The speech path is incremental: recognition, translation and speech synthesis add latency. It is not frame-synchronous dubbing or lip-sync.
- Restricted players, DRM-protected streams, browser-internal pages and some playback modes may not expose capturable audio.

## Install for local testing

1. Open this repository and download or clone it.
2. In Chrome, visit `chrome://extensions`.
3. Enable **Developer mode**.
4. Choose **Load unpacked** and select the `extension/chrome` folder.
5. Pin **BharatVoice Live** to the Chrome toolbar.

The extension is currently distributed as an unpacked development build; it is not a Chrome Web Store release.

## Start live YouTube voice-over

1. Sign in to BharatVoice in the same Chrome profile.
2. Open **Settings → Connect BharatVoice Live** and generate a temporary extension token. It expires after five minutes.
3. Open a regular YouTube lecture tab and start the video.
4. Click the pinned **BharatVoice Live** extension.
5. Expand **Connection settings**, paste the token, and keep the configured BharatVoice server URL.
6. Select the language you want to hear.
7. Confirm the audio-processing consent and press **Start live voice-over**.
8. Close the popup if you like. Translated audio continues while the session is active.
9. Reopen the extension and press **Stop** to end capture and restore the original tab audio.

If the voice-over falls behind, pause the video briefly so the speech queue can catch up. A fresh token may be needed when starting a later session.

## Privacy and permissions

- The learner initiates capture from the extension popup and explicitly consents before the tab audio is sent for processing.
- Chrome asks for access to the configured BharatVoice server origin.
- The short-lived extension token is stored in session storage, not persistent local storage.
- The token is scoped to live translation and cannot authenticate normal BharatVoice API requests.
- Provider API keys remain on the backend and are not packaged with this extension.
- The extension does not save a permanent video or raw-audio copy. With the live-processing consent checkbox, finalized source transcript segments and translated text are saved to the learner's private BharatVoice Video Learning library; learners can view and delete each session.

## Known limitations

- The playback queue is sequential and does not synchronize translated speech to the exact YouTube media clock.
- Speech-to-text, translation and text-to-speech add delay; some speech may arrive several seconds after it is spoken.
- Pause, seek, playback-speed changes, live streams, advertisements, protected content and site-specific audio behavior need real-browser validation.
- Finalized transcript segments can be saved as study material, summarized and queried with segment/audio-offset citations. Offsets refer to the captured audio session, not the exact video media clock; synchronization and seek-to-citation are not implemented.

See [the live voice-over architecture](../../docs/BROWSER_LIVE_TRANSLATION_ARCHITECTURE.md) for the processing flow and safeguards.


## Video-time provenance

During live translation, the extension samples the largest visible HTML video element's
player clock (current time, playback rate, pause state and seek epoch). The backend
associates those samples with the captured-audio sample counter and maps finalized
speech-recognition offsets to optional video-time estimates. The mapping is deliberately
conservative: it does not interpolate across seek epochs, and can omit a timecode when
samples are too far away.

These timecodes are approximate player-clock references, not frame-accurate subtitles
or automatic seek controls. The voice-over remains segment-based and may lag the original
video. Browser/site compatibility, timestamp error, latency and drift still require
testing on real supported sites. Raw tab audio/video are not persisted.
