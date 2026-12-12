# BharatVoice Live — Student Video Voice-over Architecture

## Student experience

The student opens a lecture, YouTube video or coaching video in a supported browser tab and explicitly starts BharatVoice Live from the extension popup. The extension is intended to make spoken instruction understandable in the student's chosen language, without requiring a separately uploaded copy of the video. The original speech audio is muted while translated speech is played through the browser output. The popup may be closed while capture continues; the offscreen document owns the long-running media session.

## YouTube usage and compatibility

The extension popup detects a YouTube hostname and labels the selected tab as **YouTube detected**. This is a convenience cue only: audio capture uses Chrome's generic `chrome.tabCapture` API against the active tab. It does not scrape YouTube pages, call YouTube APIs, download video files or require a video upload.

Student flow:

1. Sign in to BharatVoice and generate a five-minute extension token in Settings.
2. Open a YouTube lecture in a normal Chrome tab and start playback.
3. Open the BharatVoice Live extension, paste the token under Connection settings and choose the voice-over language.
4. Grant the requested server-origin permission, agree to tab-audio processing and start live voice-over.
5. The offscreen audio engine continues if the popup is closed. Reopen the popup and stop the session to restore the original tab audio.

The same capture path may work with other ordinary video tabs, but the extension does not guarantee compatibility with every coaching portal or media player. DRM-protected content, restricted players, browser policies, ads, live streams and site-specific playback behavior must be tested in a real browser. A YouTube hostname badge does not imply that every video or playback mode is capturable.

## Timing and voice-over behavior

The original captured speech is intentionally muted while the translated voice-over is played. The backend recognizes speech in realtime, then translates and synthesizes finalized utterances in sequence. This gives the learner a voice-over while the video is playing, but not frame-accurate dubbing: translation and synthesis add delay and translated segments can trail the video. The extension warns when the playback queue gets materially behind and suggests briefly pausing the video. It does not yet pause or seek the YouTube media element automatically, synchronize against the video's media clock, or correct drift after seeking/playback-rate changes.

## Audio path

```text
Video tab audio
      |
      v
chrome.tabCapture (user-initiated)
      |
      v
Offscreen document + AudioWorklet
      |
      | mono PCM16, 16 kHz, 200 ms frames
      v
BharatVoice live WebSocket
      |
      v
Sarvam Saaras v4 Realtime STT
      |
      | partial transcript events
      | finalized transcript segments
      v
BharatVoice backend
      |
      +--> Sarvam Translate (source -> selected language)
      |
      +--> Sarvam Bulbul TTS (selected language)
      |
      v
WAV audio segments + translated text
      |
      v
Offscreen AudioContext playback queue
      |
      v
Browser speakers
```

## Authentication

The learner requests a five-minute browser-extension token from the authenticated BharatVoice Settings page. The JWT contains a dedicated token type and `live-translation` scope. Normal API authentication explicitly rejects this token type. The extension sends it through a WebSocket subprotocol rather than a URL query string. The token is held in session storage and is not written into persistent local storage.

The Sarvam subscription key remains on the server and is never included in the extension package.

## Audio processing

Chrome's tab-capture API removes the captured tab's audio from normal playback. The worklet receives the captured signal, mixes it to mono, resamples it to 16 kHz, converts it to PCM16, and emits 200 ms frames. The worklet outputs silence to its audio destination: the original speech is not routed to the speakers. Only decoded translated WAV segments are played back.

The backend forwards PCM frames to the Saaras v4 realtime WebSocket with automatic language detection and fast partial results. Final transcript segments are translated and synthesized one at a time. A bounded queue is used so the service can warn when translation falls behind instead of silently accumulating unbounded audio.

## Operational safeguards

- Explicit user start and audio-processing consent.
- Five-minute extension-only JWT.
- Server-side provider credentials.
- Target-language validation.
- PCM frame size validation.
- Bounded translation queue and WebSocket backpressure check.
- Stop action releases the captured media stream and restores original tab audio.

## Known prototype gaps and student-learning integration

- No exact audio/video synchronization or offset correction yet; the YouTube workflow remains segment-based and may trail playback.
- One finalized utterance is translated and synthesized at a time, so latency is dependent on VAD, translation and TTS request time.
- Finalized transcript segments, translations and provider audio offsets are persisted in the user's private Video Learning library when the user accepts the explicit transcript-storage consent. Raw tab audio and video are not persisted.
- Video summaries and transcript-grounded Q&A are available from saved sessions with captured-audio offset citations. Transcript search across sessions and frame-accurate video seeking remain unimplemented.
- Site-specific media restrictions and DRM compatibility need real-browser testing.
- A WebSocket TTS implementation is a potential latency improvement where supported by the provider.
- The extension requires an explicit start action and a short-lived token copied from BharatVoice Settings; a seamless account hand-off is not implemented.
- YouTube and coaching-site compatibility must be tested in real browsers. The popup detects YouTube hostnames, but tab capture is not guaranteed for DRM-protected or restricted streams.

## Planned connection to the Study Workspace

The next video-learning milestone is to persist each finalized source transcript segment with a source-video/session ID, start and end timestamps, source language and provider metadata. The translated segment should remain linked to its source segment rather than replacing it. Those source transcript segments are passed into the same summary service and a transcript-grounded Q&A endpoint. Answers include captured-audio offsets. A direct seek action remains pending because offsets are not yet synchronized to the video's media clock.
