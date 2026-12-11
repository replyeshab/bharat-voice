# BharatVoice Live — Chrome Extension Prototype

BharatVoice Live captures speech from the video playing in the selected browser tab, streams it to BharatVoice for speech recognition and translation, and plays translated speech back through the browser.

## Current prototype scope

- Chrome Manifest V3; Chrome 116+.
- User starts capture explicitly from the extension popup.
- Captures audio from the current tab only.
- Uses Sarvam Saaras v4 real-time transcription with automatic language detection.
- Translates each finalized speech segment into the selected output language.
- Generates translated speech and plays it sequentially while the original captured speech stays muted.
- Keeps the audio capture and translation session running after the popup closes, until the user stops it or closes the captured tab.
- Does not store a recording of the captured audio.

## Setup

1. Deploy the updated BharatVoice backend with the `SARVAM_API_KEY` configured.
2. Open BharatVoice in Chrome, sign in, and navigate to **Settings → Connect BharatVoice Live**.
3. Generate a temporary extension token. It expires after five minutes.
4. In Chrome, open `chrome://extensions`, enable Developer mode, and select **Load unpacked**.
5. Select this `extension/chrome` directory.
6. Open the extension popup, paste the token, select the target language, and confirm the audio-processing consent.
7. Open a supported video tab and select **Start translation**.

The default backend URL is `https://bharat-voice.onrender.com`. Use the backend origin for your own deployment if it differs. The extension requests host permission when you start a session.

## Security and privacy

- The extension never contains the Sarvam API key.
- The token issued by BharatVoice is restricted to the live-translation WebSocket and is valid for five minutes.
- The extension keeps the token in `chrome.storage.session`, not persistent local storage.
- The extension only captures audio after the user explicitly starts it.
- Captured audio is streamed to the BharatVoice backend and configured speech/translation providers for processing.
- No raw recording is persisted by this prototype. Translated text may appear temporarily in the extension popup.

## Current limitations

- This is a developer prototype, not a Chrome Web Store release.
- The first implementation targets Chrome/Chromium browsers. Firefox and Safari require separate capture and permission implementations.
- The extension captures only the selected tab. It cannot silently capture every browser tab.
- Some sites may block or restrict audio capture, particularly protected/DRM media. A site may also pause playback when its tab is backgrounded.
- The translated audio is generated per finalized speech segment. A delay is expected, and longer translated sentences can lag behind the video.
- The prototype does not yet synchronize translated audio precisely to video timestamps, support user-controlled rewind/replay, or build lecture notes from the live transcript.
- The video itself remains visible in its original tab. The extension replaces the captured speech audio with generated translated speech; it does not redub a source video file.

## Next improvements

1. Stream Bulbul TTS audio chunks over its WebSocket API instead of making one TTS request per finalized segment.
2. Add a bounded playback queue, latency metrics, source/target segment timing and controlled resynchronization.
3. Let the learner save the live transcript as a lecture, then generate structured notes, glossary, formulas, examples, flashcards and quizzes from it.
4. Link each note section to the lecture's timestamp range.
5. Add a dedicated supported-site compatibility matrix and a separate Firefox implementation.
