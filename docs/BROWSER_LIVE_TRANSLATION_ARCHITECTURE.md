# BharatVoice Live — Student Video Voice-over Architecture

## Student experience

The student opens a lecture, YouTube video or coaching video in a supported browser tab and explicitly starts BharatVoice Live from the extension popup. The extension is intended to make spoken instruction understandable in the student's chosen language, without requiring a separately uploaded copy of the video. The original speech audio is muted while translated speech is played through the browser output. The popup may be closed while capture continues; the offscreen document owns the long-running media session.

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

- No exact audio/video synchronization or offset correction yet.
- One finalized utterance is translated and synthesized at a time, so latency is dependent on VAD, translation and TTS request time.
- The live transcript is only shown temporarily in the extension popup; it is not persisted or exported as a study note.
- No timestamp-linked study notes, video summaries, transcript search or timestamp-grounded Q&A yet.
- Site-specific media restrictions and DRM compatibility need real-browser testing.
- A WebSocket TTS implementation is a potential latency improvement where supported by the provider.
- The extension requires an explicit start action and a short-lived token copied from BharatVoice Settings; a seamless account hand-off is not implemented.
- YouTube and coaching-site compatibility must be tested in real browsers. Tab capture is not guaranteed for DRM-protected or restricted streams.

## Planned connection to the Study Workspace

The next video-learning milestone is to persist each finalized source transcript segment with a source-video/session ID, start and end timestamps, source language and provider metadata. The translated segment should remain linked to its source segment rather than replacing it. Those source transcript segments can then be passed into the same summary and grounded Q&A services used for PDF notes. Answers should cite a meaningful timestamp and provide a seek action. This transcript store and integration are planned; they are not part of the current live WebSocket flow.
