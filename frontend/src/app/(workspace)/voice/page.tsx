"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AudioLines, CheckCircle2, Mic, MicOff, ShieldCheck, Sparkles, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { ApiError, api, apiBlob } from "@/lib/api";
import { spellOutForSpeech } from "@/lib/speech";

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
  mode?: "transcribe" | "translate";
};

type BrowserRecognitionEvent = {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
};
type BrowserRecognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: BrowserRecognitionEvent) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
};
type BrowserRecognitionConstructor = new () => BrowserRecognition;

export default function VoicePage() {
  const [language, setLanguage] = useState("en-IN");
  const [speechMode, setSpeechMode] = useState<"transcribe" | "translate">("transcribe");
  const [playbackMode, setPlaybackMode] = useState<"natural" | "spell">("natural");
  const [transcript, setTranscript] = useState("");
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [provider, setProvider] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [recognizedCommand, setRecognizedCommand] = useState<{ label: string; href: string } | null>(null);
  const router = useRouter();
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const browserRecognitionRef = useRef<BrowserRecognition | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      if (recorderRef.current?.state === "recording") recorderRef.current.stop();
      browserRecognitionRef.current?.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  useEffect(() => {
    if (!audioUrl || !audioRef.current) return;
    void audioRef.current.play().then(() => {
      setNotice("Playing generated speech audio.");
    }).catch(() => {
      setNotice("Audio is ready. Press Play in the audio player below.");
    });
  }, [audioUrl]);

  function matchVoiceCommand(value: string): { label: string; href: string } | null {
    const normalized = value
      .toLowerCase()
      .replace(/[.,!?]/g, " ")
      .replace(/\s+/g, " ")
      .replace(/^(?:hey )?bharat voice /, "")
      .replace(/^(?:please |can you |could you |would you )/, "")
      .replace(/\b(?:please|for me|now)\b/g, "")
      .replace(/\s+/g, " ")
      .trim();

    const commands: Array<{ pattern: RegExp; label: string; href: string }> = [
      { pattern: /\b(?:open|go to|show|navigate to|take me to)\b.*\b(?:dashboard|home|overview)\b/, label: "Open dashboard", href: "/dashboard" },
      { pattern: /\b(?:scan|upload|start|open)\b.*\b(?:newspaper|scan)\b/, label: "Scan a newspaper", href: "/scan" },
      { pattern: /\b(?:open|go to|show|navigate to)\b.*\b(?:reader|translation reader|translator)\b/, label: "Open translation reader", href: "/reader" },
      { pattern: /\b(?:open|go to|show|navigate to)\b.*\b(?:languages|language library)\b/, label: "Open language library", href: "/languages" },
      { pattern: /\b(?:open|go to|show|navigate to)\b.*\bhistory\b/, label: "Open history", href: "/history" },
      { pattern: /\b(?:open|go to|show|navigate to)\b.*\bsettings\b/, label: "Open settings", href: "/settings" },
      { pattern: /\b(?:open|go to|show|navigate to)\b.*\bvoice assistant\b/, label: "Open voice assistant", href: "/voice" },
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
      form.append("mode", speechMode);
      const result = await api<SpeechResult>("/ai/speech-to-text", { method: "POST", body: form });
      setTranscript(result.transcript);
      setProvider(result.provider || "Sarvam Saaras v4");
      const command = matchVoiceCommand(result.transcript);
      setRecognizedCommand(command);
      setNotice(command
        ? `Command understood: ${command.label}. Select Run command to continue.`
        : result.transcript.trim()
          ? speechMode === "translate"
            ? "Your speech has been translated into English. You can edit it before listening."
            : "Transcription complete. You can edit the text before listening."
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
      setNotice("Listening… Speak clearly. This recording will stop automatically after 25 seconds.");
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


  function startBrowserRecognition() {
    setError("");
    setNotice("");
    setProvider("");
    setAudioUrl("");
    setTranscript("");
    setRecognizedCommand(null);

    if (speechMode === "translate" && language.toLowerCase().startsWith("en")) {
      setError("Choose a non-English spoken language to translate into English, or switch to transcription mode.");
      return;
    }

    const browserWindow = window as unknown as {
      SpeechRecognition?: BrowserRecognitionConstructor;
      webkitSpeechRecognition?: BrowserRecognitionConstructor;
    };
    const Recognition = browserWindow.SpeechRecognition || browserWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setError("This browser does not provide built-in speech recognition. Use the main Sarvam microphone button, or open Bharat Voice in Chrome or Edge.");
      return;
    }

    try {
      const recognition = new Recognition();
      recognition.lang = language;
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.onresult = (event) => {
        const spoken = Array.from(event.results)
          .map((part) => part[0]?.transcript ?? "")
          .join(" ")
          .trim();

        if (!spoken) {
          setError("The browser did not detect any speech. Try speaking closer to the microphone.");
          return;
        }

        if (speechMode === "translate") {
          setTranscribing(true);
          setNotice("Speech captured. Translating it into English…");
          setProvider("Browser speech recognition");
          void api<{ translated_text: string; provider?: string }>("/ai/translate", {
            method: "POST",
            body: JSON.stringify({
              text: spoken,
              source_language: language,
              target_language: "en",
            }),
          }).then((result) => {
            setTranscript(result.translated_text);
            setProvider("Browser speech recognition + Sarvam Translate");
            setNotice("Speech recognized in the selected language and translated into English. Review the result before listening.");
          }).catch((caught) => {
            setTranscript(spoken);
            setProvider("Browser speech recognition");
            setError(caught instanceof ApiError
              ? `Speech was captured, but translation failed: ${caught.message}`
              : "Speech was captured, but it could not be translated. Your original transcript is available above.");
            setNotice("");
          }).finally(() => {
            setTranscribing(false);
          });
          return;
        }

        setTranscript(spoken);
        setProvider("Browser speech recognition");
        const command = matchVoiceCommand(spoken);
        setRecognizedCommand(command);
        setNotice(command
          ? `Command understood: ${command.label}. Select Run command to continue.`
          : "Browser speech recognition completed. Review the transcript before using it.");
      };

      recognition.onerror = (event) => {
        setError(event.error === "not-allowed"
          ? "Microphone permission was denied. Allow microphone access for this site in your browser settings."
          : `Browser speech recognition failed (${event.error || "unknown error"}). Try the main Sarvam microphone button instead.`);
      };
      recognition.onend = () => {
        setListening(false);
        browserRecognitionRef.current = null;
      };
      browserRecognitionRef.current = recognition;
      recognition.start();
      setListening(true);
      setNotice(speechMode === "translate"
        ? "Listening with your browser. The captured transcript will be translated into English."
        : "Using your browser's microphone speech recognition…");
    } catch {
      setListening(false);
      browserRecognitionRef.current = null;
      setError("The browser could not start speech recognition. Check microphone permission and try again.");
    }
  }

  function stopRecording() {
    if (timerRef.current) clearTimeout(timerRef.current);
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
    if (browserRecognitionRef.current) {
      browserRecognitionRef.current.stop();
      browserRecognitionRef.current = null;
      setListening(false);
    }
  }

  async function readAloud() {
    if (!transcript.trim()) return;
    setError("");
    setNotice("");
    setAudioUrl("");
    const outputLanguage = speechMode === "translate" ? "en" : language;

    if (playbackMode === "spell") {
      if (!("speechSynthesis" in window)) {
        setError("This browser does not support character-by-character speech playback.");
        return;
      }
      window.speechSynthesis.cancel();
      const spelling = spellOutForSpeech(transcript, outputLanguage);
      const utterance = new SpeechSynthesisUtterance(spelling);
      utterance.lang = outputLanguage;
      utterance.rate = 0.78;
      utterance.onend = () => setNotice("Character-by-character playback complete.");
      utterance.onerror = () => setError("The installed browser voice could not spell this script. Try another voice or language.");
      window.speechSynthesis.speak(utterance);
      setProvider("Browser speech voice · spelling mode");
      setNotice("Spelling text character by character with your device's voice. Pronunciation depends on the installed voice.");
      return;
    }

    setNotice("Preparing audio…");
    try {
      const audioBlob = await apiBlob("/ai/text-to-speech", {
        method: "POST",
        body: JSON.stringify({ text: transcript.slice(0, 30000), language: outputLanguage }),
      });
      const nextUrl = URL.createObjectURL(audioBlob);
      setAudioUrl(nextUrl);
      setNotice("Audio is ready. Press play below to listen.");
      setProvider("Sarvam Bulbul v3");
    } catch (caught) {
      if ("speechSynthesis" in window) {
        const browserVoice = window.speechSynthesis.getVoices().find((voice) =>
          voice.lang.toLowerCase().startsWith(outputLanguage.toLowerCase().split("-")[0])
        );
        if (browserVoice) {
          window.speechSynthesis.cancel();
          const utterance = new SpeechSynthesisUtterance(transcript);
          utterance.lang = outputLanguage;
          utterance.voice = browserVoice;
          utterance.onend = () => setNotice("Playback complete.");
          utterance.onerror = () => setError("The installed browser voice could not read this text.");
          window.speechSynthesis.speak(utterance);
          setNotice("Using an installed browser voice because server speech was unavailable.");
          setProvider("Device speech voice");
          return;
        }
      }
      setError(caught instanceof Error ? caught.message : "Server text-to-speech could not generate audio. No compatible browser voice is installed.");
      setNotice("");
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
          <small>{speechMode === "translate" ? "Saaras will translate supported speech into English. English audio playback is available." : selectedLanguage?.tts ? "Saaras transcription and Bulbul audio are available for this language." : "Saaras transcription is available, but Bulbul does not provide a voice for this language. Bharat Voice will try your device's installed voice."}</small>
          <label className="form-label" htmlFor="speech-mode">Voice result</label>
          <select id="speech-mode" className="field" value={speechMode} disabled={listening || transcribing} onChange={(event) => {setSpeechMode(event.target.value as "transcribe" | "translate");setTranscript("");setAudioUrl("");setRecognizedCommand(null);setError("");setNotice("");}}>
            <option value="transcribe">Transcribe in the original language</option>
            <option value="translate">Translate spoken language into English</option>
          </select>
          <small>Translate mode is useful for supported Indian languages, including Santali. The result appears in English.</small>
        </div>

        <textarea
          className="transcript-box"
          aria-label="Voice transcript"
          placeholder="Your transcription will appear here. You can edit it before listening…"
          value={transcript}
          onChange={(event) => setTranscript(event.target.value)}
          rows={5}
        />

        <div className="voice-language-control" style={{marginTop:12}}>
          <label className="form-label" htmlFor="playback-mode">Reading style</label>
          <select id="playback-mode" className="field" value={playbackMode} onChange={(event) => {setPlaybackMode(event.target.value as "natural"|"spell");setAudioUrl("");setError("");setNotice("");}}>
            <option value="natural">Read naturally</option>
            <option value="spell">Spell out character by character</option>
          </select>
          <small>{playbackMode === "spell" ? "English letters are spoken by name. Other scripts are separated into visible character clusters; pronunciation depends on your device voice." : "Read the transcript as normal sentences using the selected language."}</small>
        </div>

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
            <Volume2 size={15} /> {playbackMode === "spell" ? "Spell transcript out" : "Read transcript aloud"}
          </button>
          <button
            className="btn btn-secondary"
            onClick={startBrowserRecognition}
            disabled={listening || transcribing || (speechMode === "translate" && language.toLowerCase().startsWith("en"))}
            title={speechMode === "translate" ? "Recognize the selected language, then translate the transcript into English." : "Use your browser's built-in speech recognition."}
          >
            Use browser microphone instead
          </button>
        </div>
        {speechMode === "translate" && (
          <p className="field-help" style={{ width: "min(100%, 620px)", textAlign: "center", marginTop: 2 }}>
            Browser fallback first recognizes speech in the selected language, then translates the transcript into English. This requires browser speech recognition and a configured Sarvam Translate route. Choose a non-English spoken language.
          </p>
        )}

        {audioUrl && <div className="voice-audio-player"><AudioLines size={17} /><div><strong>Audio ready</strong><audio ref={audioRef} controls preload="auto" src={audioUrl} onPlay={() => setNotice("Playing generated speech audio.")} onEnded={() => setNotice("Playback complete.")} onError={() => setError("The generated audio could not be played. Try again or check the backend TTS service.")}>Your browser does not support audio playback.</audio></div></div>}
        {provider && <div className="voice-provider"><CheckCircle2 size={14} /> Last service: {provider}</div>}
        {notice && <div className="alert alert-info voice-feedback" role="status">{notice}</div>}
        {error && <div className="alert alert-danger voice-feedback" role="alert">{error}</div>}
      </div>

      <div className="alert alert-info voice-info-note" style={{ marginTop: 15 }}>
        <ShieldCheck size={14} style={{ display: "inline", verticalAlign: "middle", marginRight: 6 }} />
        Microphone access starts only after you press the button. Short clips (up to 25 seconds) are sent to Sarvam for transcription or translation into English. A browser speech-recognition fallback is also available. English navigation commands include “open dashboard”, “scan a newspaper”, “open reader”, “open languages”, “open history” and “open settings”. Saaras supports English, Bodo and Santali among its documented languages; Gondi, Mundari, Khasi, Garo and Kokborok are shown as research-only because this speech route does not yet support them.
        <Sparkles size={13} style={{ display: "inline", verticalAlign: "middle", marginLeft: 6 }} />
      </div>
    </>
  );
}
