# Chrome live video-clock acceptance checklist

The browser clock feature is implemented, but timestamp accuracy and player compatibility remain unmeasured until this checklist is completed on a real Chrome installation.

## Test setup

Record Chrome version, operating system, extension commit SHA, backend commit SHA, site/player, content type, expected duration, source URL class (do not store a private watch URL in the public report), audio/video language and playback rate. Use public/licensed test material and an account that is permitted to capture it.

For each observation, note:
- the manually observed player `currentTime` at the beginning/end of a spoken interval;
- the BharatVoice transcript's captured-audio start/end and optional video start/end;
- mapping method (interpolated/nearest/unmapped);
- whether a seek, pause, rate change, ad transition or source replacement occurred;
- perceived transcript/translation latency and any dropped or duplicated segment.

Do not treat the audio-relative offset as the expected video time. Read the player clock directly for the reference.

## Required scenarios

| Scenario | Steps | Acceptance observation |
|---|---|---|
| Normal playback | Play continuously for 2–3 minutes | Video-time coverage and start/end error |
| Pause/resume | Pause mid-utterance, wait, resume | No video clock advances during the pause; audio/video alignment after resume |
| Slow playback | Test 0.5x and 0.75x | Estimated time follows actual player rate |
| Fast playback | Test 1.25x and 2x | No monotonic drift or reversed intervals |
| Seek forward | Seek at least 30 seconds forward while capture continues | No mapping interpolated across the seek epoch |
| Seek backward | Seek back into already watched material | New epoch, no negative or reversed video intervals |
| Source replacement | Change video without closing the tab | Old source samples are not reused for the new source |
| Ad transition | Allow a normal ad break on a supported site | Mark source discontinuity and inspect recovery |
| Tab close | Close the active video tab | Capture and clock sampler stop cleanly |
| Long session | Run at least 20 minutes | Clock buffer remains bounded; inspect cumulative error and missed segments |
| Unsupported player | Test a DRM/restricted player | Clear failure/fallback; no claim of compatibility |

Repeat each scenario at least five times across two supported sites before setting a release threshold. Keep site support explicit; a working YouTube test does not establish universal HTML video compatibility.

## Dataset row

One row per transcript segment whose reference player-clock interval has been manually checked:

```json
{
  "scenario": "pause_resume",
  "expected_video_start_s": 34.0,
  "expected_video_end_s": 38.5,
  "predicted_video_start_s": 34.3,
  "predicted_video_end_s": 38.8
}
```

Use JSON null for a missing prediction. Include a companion run manifest with Chrome/site/OS/version details. Do not store personal URLs or auth tokens in public benchmark data.

## Scoring

From `backend/`:

```bash
python -m app.evaluation.video_clock_metrics --dataset /secure/path/video-clock.jsonl --output video-clock-report.json
```

Inspect coverage and p50/p95 absolute error for each scenario. A missing estimate is a coverage failure, not a zero-error success. Report signed bias too; consistent positive drift can be hidden by absolute-error averages.

## Current limitations

- Samples are associated with the PCM sample counter and observation age; this is best-effort clock estimation, not a hardware-synchronized media timeline.
- Voice-over remains segment-based and can lag the source.
- There is no click-to-seek UI, frame-accurate captioning or automatic long-term drift correction.
- Ads, multiple simultaneous video elements, source replacement, restricted content and site-specific players require explicit compatibility tests.
