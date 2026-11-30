"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AudioLines, CheckCircle2, Mic, MicOff, ShieldCheck, Sparkles, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { ApiError, api, apiBlob } from "@/lib/api";

const speechLanguages = [
  { code: "en-IN", name: "English (India)", native: "English", tts: true },
  { code: "hi-IN", name: "Hindi", native: "हिन्दी", tts: true },
  { code: "bn-IN", name: "Bengali", native: "বাংলা", tts: true },
  { code: "as-IN", name: "Assamese", native: "অসমীয়া", tts: false },
  { code: "od-IN", name: "Odia", native: "ଓଡ଼ିଆ", tts: true },
  { code: "ta-IN", name: "Tamil", native: "தமிழ்", tts: true },
  { code: "te-IN", name: "Telugu", native: "తెలుగు", tts: true },
  { code: "brx-IN", name: "Bodo", native: "बड़ो", tts: false },
  { code: "sat-IN", name: "Santali", native: "ᱥᱟᱱᱛᱟᱲᱤ", tts: false },
  { code: "gu-IN", name: "Gujarati", native: "ગુજરાતી", tts: true },
  { code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ", tts: true },
  { code: "ml-IN", name: "Malayalam", native: "മലയാളം", tts: true },
  { code: "mr-IN", name: "Marathi", native: "मराठी", tts: true },
  { code: "pa-IN", name: "Punjabi", native: "ਪੰਜਾਬੀ", tts: true },
  { code: "doi-IN", name: "Dogri", native: "डोगरी", tts: false },
  { code: "kok-IN", name: "Konkani", native: "कोंकणी", tts: false },
  { code: "ks-IN", name: "Kashmiri", native: "कॉशुर", tts: false },
  { code: "mai-IN", name: "Maithili", native: "मैथिली", tts: false },
  { code: "mni-IN", name: "Manipuri", native: "ꯃꯤꯇꯩꯂꯣꯟ", tts: false },
  { code: "ne-IN", name: "Nepali", native: "नेपाली", tts: false },
  { code: "sa-IN", name: "Sanskrit", native: "संस्कृतम्", tts: false },
  { code: "sd-IN", name: "Sindhi", native: "سنڌي", tts: false },
  { code: "ur-IN", name: "Urdu", native: "اردو", tts: false },
];

const researchLanguages = [
  { code: "gon", label: "Gondi — speech model not integrated yet" },
  { code: "unr", label: "Mundari — speech model not integrated yet" },
  { code: "kha", label: "Khasi — speech model not integrated yet" },
  { code: "grt", label: "Garo — speech model not integrated yet" },
  { code: "trp", label: "Kokborok — speech model not integrated yet" },
];

type SpeechResult = {
  transcript: string;
  language_code?: string | null;
  language_probability?: number | null;
  provider: string;
};

export default function VoicePage() {
  const [language, setLanguage] = useState("en-IN");
  const [transcript, setTranscript] = useState("");
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [provider, setProvider] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const [recognizedCommand, setRecognizedCommand] = useState<{ label: string; href: string } | null>(null);
  const router = useRouter();
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      if (recorderRef.current?.state === "recording") recorderRef.current.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  function matchVoiceCommand(value: string): { label: string; href: string } | null {
    const normalized = value
      .toLowerCase()
      .replace(/[.,!?]/g, " ")
      .replace(/\\s+/g, " ")
      .trim();

    const commands: Array<{ pattern: RegExp; label: string; href: string }> = [
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to|take me to) (?:the )?(?:dashboard|home|overview)$/, label: "Open dashboard", href: "/dashboard" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:scan (?:a )?newspaper|start (?:a )?scan|open scan|upload (?:a )?newspaper)$/, label: "Scan a newspaper", href: "/scan" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to) (?:the )?(?:reader|translation reader|translator)$/, label: "Open translation reader", href: "/reader" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to) (?:the )?(?:languages|language library)$/, label: "Open language library", href: "/languages" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to) (?:the )?history$/, label: "Open history", href: "/history" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to) (?:the )?settings$/, label: "Open settings", href: "/settings" },
      { pattern: /^(?:(?:hey )?bharat voice )?(?:please )?(?:open|go to|show|navigate to) (?:the )?voice assistant$/, label: "Open voice assistant", href: "/voice" },
    ];
    const match = commands.find((command) => command.pattern.test(normalized));
    return match ? { label: match.label, href: match.href } : null;
  }

  async function transcribeRecording(blob: Blob, mimeType: string) {
    if (!blob.size) {
      setError("No audio was captured. Check microphone permission and try again.");
      return;
    }
    setTranscribing(true);
    setError("");
    setNotice("Sending your short recording for transcription…");
    try {
      const extension = mimeType.includes("mp4") ? "m4a" : mimeType.includes("ogg") ? "ogg" : "webm";
      const audioFile = new File([blob], `bharat-voice-recording.${extension}`, { type: mimeType || "audio/webm" });
      const form = new FormData();
      form.append("file", audioFile);
      form.append("language_code", language);
      const result = await api<SpeechResult>("/ai/speech-to-text", { method: "POST", body: form });
      setTranscript(result.transcript);
      setProvider(result.provider || "Sarvam Saaras v4");
      const command = matchVoiceCommand(result.transcript);
      setRecognizedCommand(command);
      setNotice(command
        ? `Command understood: ${command.label}. Select Run command to continue.`
        : result.transcript.trim()
          ? "Transcription complete. You can edit the text before listening."
          : "No speech was detected. Try a clearer or slightly longer recording.");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        setError("Your session has expired. Sign in again, then retry the microphone.");
      } else if (caught instanceof ApiError && caught.status === 404) {
        setError("The deployed backend does not expose the speech endpoint yet. Confirm the latest backend deployment is Live.");
      } else if (caught instanceof ApiError && caught.status === 413) {
        setError("The recording exceeded the upload limit. Please record a shorter clip.");
      } else if (caught instanceof ApiError && caught.status === 503) {
        setError("Speech recognition is not configured on the backend. Check that SARVAM_API_KEY is set in Render.");
      } else {
        setError(caught instanceof Error ? caught.message : "Speech recognition failed. Please try again.");
      }
      setNotice("");
    } finally {
      setTranscribing(false);
    }
  }

  async function startRecording() {
    setError("");
    setNotice("");
    setProvider("");
    setAudioUrl("");
    setRecognizedCommand(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser cannot record microphone audio. Open Bharat Voice in the latest Chrome or Edge over HTTPS.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;
      chunksRef.current = [];
      const preferredMime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = preferredMime ? new MediaRecorder(stream, { mimeType: preferredMime }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        setError("The browser could not record microphone audio. Check permissions and try again.");
        setListening(false);
      };
      recorder.onstop = () => {
        const actualMime = recorder.mimeType || chunksRef.current[0]?.type || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: actualMime });
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        setListening(false);
        if (timerRef.current) clearTimeout(timerRef.current);
        void transcribeRecording(blob, actualMime);
      };
      recorder.start(250);
      setListening(true);
      setNotice("Listening… Speak clearly. This recording will stop automatically after 28 seconds.");
      timerRef.current = setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 25_000);
    } catch (caught) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      setListening(false);
      const message = caught instanceof Error ? caught.message : "Microphone permission was not granted.";
      setError(message.includes("Permission") || message.includes("denied")
        ? "Microphone access was denied. Allow microphone access for this Vercel site in your browser settings."
        : "Could not start the microphone. Make sure no other app is blocking it and try again.");
    }
  }

  function stopRecording() {
    if (timerRef.current) clearTimeout(timerRef.current);
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
  }

  async function readAloud() {
    if (!transcript.trim()) return;
    setError("");
    setNotice("Preparing audio…");
    setAudioUrl("");
    try {
      const audioBlob = await apiBlob("/ai/text-to-speech", {
        method: "POST",
        body: JSON.stringify({ text: transcript.slice(0, 2500), language }),
      });
      const nextUrl = URL.createObjectURL(audioBlob);
      setAudioUrl(nextUrl);
      setNotice("Audio is ready. Press play below to listen.");
      setProvider("Sarvam Bulbul v3");
    } catch (caught) {
      // Bulbul TTS covers a smaller set than Saaras STT; use a device voice when available.
      const baseLanguage = language.split("-")[0].toLowerCase();
      const browserVoices = "speechSynthesis" in window ? window.speechSynthesis.getVoices() : [];
      const matchingVoice = browserVoices.find((voice) => voice.lang.toLowerCase().startsWith(baseLanguage));
      if (matchingVoice && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(transcript);
        utterance.lang = language;
        utterance.voice = matchingVoice;
        window.speechSynthesis.speak(utterance);
        setNotice("Playing with your device’s installed speech voice. Voice availability depends on your browser and operating system.");
        setProvider("Device speech voice");
      } else {
        setError(caught instanceof Error ? caught.message : "Text-to-speech is not available for this language on this device.");
        setNotice("");
      }
    }
  }

  function clearTranscript() {
    setTranscript("");
    setAudioUrl("");
    setRecognizedCommand(null);
    setError("");
    setNotice("");
    setProvider("");
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  const selectedLanguage = speechLanguages.find((item) => item.code === language);

  return (
    <>
      <PageTitle
        eyebrow="SPEAK & LISTEN"
        title="Your voice is a way in."
        subtitle="Speak naturally to create a transcript, or say a simple command such as “open dashboard” or “scan a newspaper” to move around your workspace."
        action={<StatusPill tone="info">Sarvam Saaras v4 · Bulbul v3</StatusPill>}
      />

      <div className="card voice-panel voice-experience-card">
        <span className="eyebrow">VOICE INPUT</span>
        <div className="mic-orbit">
          <span className="mic-ring" /><span className="mic-ring" />
          <button
            className={`mic-button ${listening ? "listening" : ""}`}
            aria-label={listening ? "Stop recording" : "Start voice recording"}
            onClick={listening ? stopRecording : startRecording}
            disabled={transcribing}
          >
            {listening ? <MicOff size={28} /> : <Mic size={28} />}
          </button>
        </div>
        <h2>{listening ? "Listening…" : transcribing ? "Transcribing your voice…" : "What would you like to say?"}</h2>
        <p>
          {listening
            ? "Speak naturally. Tap the microphone again to finish early."
            : transcribing
              ? "Your recording is being transcribed securely through your configured speech provider."
              : "Tap the microphone to record up to 25 seconds. You can edit the transcript, run a navigation command, or listen with text-to-speech."}
        </p>

        <div className="voice-language-control">
          <label className="form-label" htmlFor="voice-language">Spoken language</label>
          <select id="voice-language" className="field" value={language} disabled={listening || transcribing} onChange={(event) => setLanguage(event.target.value)}>
            {speechLanguages.map((item) => (
              <option key={item.code} value={item.code}>{item.native} — {item.name}{item.tts ? "" : " · device voice for audio"}</option>
            ))}
            <optgroup label="Research languages — speech model not integrated">
              {researchLanguages.map((item) => <option key={item.code} value={item.code} disabled>{item.label}</option>)}
            </optgroup>
          </select>
          <small>{selectedLanguage?.tts ? "Speech recognition and server-generated audio are available for this language." : "Speech recognition is provider-listed. For listening, Bharat Voice will try a matching voice installed on your device."}</small>
        </div>

        <textarea
          className="transcript-box"
          aria-label="Voice transcript"
          placeholder="Your transcription will appear here. You can edit it before listening…"
          value={transcript}
          onChange={(event) => setTranscript(event.target.value)}
          rows={5}
        />

        {recognizedCommand && (
          <div className="voice-command-detected" role="status">
            <div>
              <strong>Voice command detected</strong>
              <span>{recognizedCommand.label}</span>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => router.push(recognizedCommand.href)}
            >
              Run command
            </button>
          </div>
        )}

        <div className="voice-action-row">
          <button className="btn btn-secondary" onClick={clearTranscript} disabled={listening || transcribing || (!transcript && !audioUrl)}>Clear</button>
          <button className="btn btn-primary" onClick={readAloud} disabled={!transcript.trim() || listening || transcribing}>
            <Volume2 size={15} /> Read transcript aloud
          </button>
        </div>

        {audioUrl && <div className="voice-audio-player"><AudioLines size={17} /><div><strong>Audio ready</strong><audio controls src={audioUrl}>Your browser does not support audio playback.</audio></div></div>}
        {provider && <div className="voice-provider"><CheckCircle2 size={14} /> Last service: {provider}</div>}
        {notice && <div className="alert alert-info voice-feedback" role="status">{notice}</div>}
        {error && <div className="alert alert-danger voice-feedback" role="alert">{error}</div>}
      </div>

      <div className="alert alert-info voice-info-note" style={{ marginTop: 15 }}>
        <ShieldCheck size={14} style={{ display: "inline", verticalAlign: "middle", marginRight: 6 }} />
        Microphone access starts only after you press the button. Short clips (up to 25 seconds) are sent to your configured Sarvam API for transcription. English navigation commands include “open dashboard”, “scan a newspaper”, “open reader”, “open languages”, “open history” and “open settings”. Saaras supports English, Bodo and Santali among its documented languages; Gondi, Mundari, Khasi, Garo and Kokborok are shown as research-only because this speech route does not yet support them.
        <Sparkles size={13} style={{ display: "inline", verticalAlign: "middle", marginLeft: 6 }} />
      </div>
    </>
  );
}
