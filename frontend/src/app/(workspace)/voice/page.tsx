"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeftRight, AudioLines, CheckCircle2, Mic, MicOff, ShieldCheck, Sparkles, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { ApiError, api, apiBlob, type DocumentRecord } from "@/lib/api";
import { spellOutForSpeech } from "@/lib/speech";

const speechLanguages = [
  { code: "en-IN", name: "English (India)", native: "English", tts: true },
  { code: "hi-IN", name: "Hindi", native: "हिन्दी", tts: true },
  { code: "bn-IN", name: "Bengali", native: "বাংলা", tts: true },
  { code: "as-IN", name: "Assamese", native: "অসমীয়া", region: "Northeast", tts: false },
  { code: "od-IN", name: "Odia", native: "ଓଡ଼ିଆ", tts: true },
  { code: "ta-IN", name: "Tamil", native: "தமிழ்", tts: true },
  { code: "te-IN", name: "Telugu", native: "తెలుగు", tts: true },
  { code: "brx-IN", name: "Bodo", native: "बड़ो", region: "Northeast · tribal", tts: false },
  { code: "sat-IN", name: "Santali", native: "ᱥᱟᱱᱛᱟᱲᱤ", region: "Eastern India · tribal", tts: false },
  { code: "gu-IN", name: "Gujarati", native: "ગુજરાતી", tts: true },
  { code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ", tts: true },
  { code: "ml-IN", name: "Malayalam", native: "മലയാളം", tts: true },
  { code: "mr-IN", name: "Marathi", native: "मराठी", tts: true },
  { code: "pa-IN", name: "Punjabi", native: "ਪੰਜਾਬੀ", tts: true },
  { code: "doi-IN", name: "Dogri", native: "डोगरी", tts: false },
  { code: "kok-IN", name: "Konkani", native: "कोंकणी", tts: false },
  { code: "ks-IN", name: "Kashmiri", native: "कॉशुर", tts: false },
  { code: "mai-IN", name: "Maithili", native: "मैथिली", tts: false },
  { code: "mni-IN", name: "Manipuri", native: "ꯃꯤꯇꯩꯂꯣꯟ", region: "Northeast", tts: false },
  { code: "ne-IN", name: "Nepali", native: "नेपाली", tts: false },
  { code: "sa-IN", name: "Sanskrit", native: "संस्कृतम्", tts: false },
  { code: "sd-IN", name: "Sindhi", native: "سنڌي", tts: false },
  { code: "ur-IN", name: "Urdu", native: "اردو", tts: false },
];

function speechLanguageOptionLabel(item: (typeof speechLanguages)[number], showPlaybackHint = false) {
  return `${item.native} — ${item.name}${item.region ? ` · ${item.region}` : ""}${showPlaybackHint && !item.tts ? " · device voice for playback" : ""}`;
}

const researchLanguages = [
  { code: "gon", label: "Gondi — SraVaani ASR candidate; not integrated or field-tested here" },
  { code: "unr", label: "Mundari — no validated ASR route integrated yet" },
  { code: "kha", label: "Khasi — no validated ASR route integrated yet" },
  { code: "grt", label: "Garo — SraVaani ASR candidate; not integrated or field-tested here" },
  { code: "trp", label: "Kokborok — SraVaani ASR candidate; not integrated or field-tested here" },
];

type SpeechResult = {
  transcript: string;
  language_code?: string | null;
  language_probability?: number | null;
  provider: string;
  mode?: "transcribe" | "translate";
};

type NewsChatSource = {
  reference_id: number;
  page_number: number | null;
  excerpt: string;
};
type NewsChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: NewsChatSource[];
  responseLanguage?: string;
  languageNote?: string;
};
type NewsChatResult = {
  answer: string;
  sources: NewsChatSource[];
  model: string;
  grounded: boolean;
  response_language: string;
};
type SpeechTranslationResult = {
  transcript: string;
  translated_text: string;
  source_language: string;
  target_language: string;
  language_probability?: number | null;
  provider: string;
  auto_detected: boolean;
};
const CHAT_RESPONSE_LANGUAGES = new Set([
  "en", "hi", "bn", "mr", "te", "ta", "gu", "kn", "ml", "or", "pa",
]);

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
  const [language, setLanguage] = useState("auto");
  const [speechMode, setSpeechMode] = useState<"transcribe" | "translate">("translate");
  const [playbackMode, setPlaybackMode] = useState<"natural" | "spell">("natural");
  const [transcript, setTranscript] = useState("");
  const [sourceTranscript, setSourceTranscript] = useState("");
  const [detectedSpokenLanguage, setDetectedSpokenLanguage] = useState("");
  const [translationSourceLanguage, setTranslationSourceLanguage] = useState("auto");
  const [translationTargetLanguage, setTranslationTargetLanguage] = useState("hi-IN");
  const [listening, setListening] = useState(false);
  const [startingRecording, setStartingRecording] = useState(false);
  const [detectedLanguageConfidence, setDetectedLanguageConfidence] = useState<number | null>(null);
  const [transcribing, setTranscribing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [provider, setProvider] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedDocument, setSelectedDocument] = useState("");
  const [chatQuestion, setChatQuestion] = useState("");
  const [chatInputLanguage, setChatInputLanguage] = useState("auto");
  const [chatResponseLanguage, setChatResponseLanguage] = useState("en-IN");
  const [chatMicListening, setChatMicListening] = useState(false);
  const [chatDetectedLanguage, setChatDetectedLanguage] = useState("");
  const [chatMessages, setChatMessages] = useState<NewsChatMessage[]>([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [chatError, setChatError] = useState("");
  const [chatModel, setChatModel] = useState("");
  const [chatAudioUrl, setChatAudioUrl] = useState("");
  const chatAudioRef = useRef<HTMLAudioElement | null>(null);
  const [recognizedCommand, setRecognizedCommand] = useState<{ label: string; href: string } | null>(null);
  const router = useRouter();
  const recorderRef = useRef<MediaRecorder | null>(null);
  const startingRecordingRef = useRef(false);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const browserRecognitionRef = useRef<BrowserRecognition | null>(null);
  const chatMicModeRef = useRef(false);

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

  useEffect(() => {
    let active = true;
    api<DocumentRecord[]>("/documents?limit=100").then((rows) => {
      if (!active) return;
      const ready = rows.filter((item) => item.status === "completed");
      setDocuments(ready);
      setSelectedDocument((current) => current && ready.some((item) => item.id === current)
        ? current
        : ready[0]?.id ?? "");
    }).catch((caught) => {
      if (active) setChatError(caught instanceof Error ? caught.message : "Could not load your newspapers.");
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    return () => {
      if (chatAudioUrl) URL.revokeObjectURL(chatAudioUrl);
    };
  }, [chatAudioUrl]);

  useEffect(() => {
    if (!chatAudioUrl || !chatAudioRef.current) return;
    void chatAudioRef.current.play().catch(() => {
      setNotice("The answer audio is ready. Press Play in the answer player.");
    });
  }, [chatAudioUrl]);

  async function askNewspaper(
    questionOverride?: string,
    detectedLanguage?: string | null,
    speakReply = false,
  ) {
    const question = (questionOverride ?? chatQuestion).trim();
    if (!selectedDocument) {
      setChatError("Upload and finish OCR on a newspaper before asking questions.");
      return;
    }
    if (!question) {
      setChatError("Ask a question about the selected newspaper.");
      return;
    }
    const responseLanguage = chatResponseLanguage.toLowerCase().split("-", 1)[0];
    if (!CHAT_RESPONSE_LANGUAGES.has(responseLanguage)) {
      setChatError("Choose a supported answer language.");
      return;
    }
    setChatBusy(true);
    setChatError("");
    setChatAudioUrl("");
    try {
      const result = await api<NewsChatResult>("/ai/news-chat", {
        method: "POST",
        body: JSON.stringify({
          document_id: selectedDocument,
          question,
          response_language: responseLanguage,
          detected_language: speakReply ? detectedLanguage ?? undefined : undefined,
          history: chatMessages.slice(-6).map(({ role, content }) => ({ role, content })),
        }),
      });
      const answerLanguage = result.response_language || responseLanguage;
      const detectedCode = detectedLanguage?.toLowerCase().split("-", 1)[0];
      const languageName = (code: string) =>
        speechLanguages.find((item) => item.code.toLowerCase().startsWith(code))?.name ?? code;
      const languageNote = detectedCode && detectedCode !== answerLanguage
        ? `Spoken input: ${languageName(detectedCode)} · Reply language: ${languageName(answerLanguage)}.`
        : undefined;
      setChatMessages((current) => [
        ...current,
        { role: "user", content: question },
        { role: "assistant", content: result.answer, sources: result.sources, responseLanguage: answerLanguage, languageNote },
      ]);
      setChatModel(result.model);
      setChatDetectedLanguage(detectedLanguage || "");
      setChatQuestion("");
      if (speakReply && result.answer.trim()) {
        await readChatAnswer(result.answer, answerLanguage, true);
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 503) {
        setChatError("The newspaper assistant needs SARVAM_API_KEY on the backend.");
      } else if (caught instanceof ApiError && caught.status === 409) {
        setChatError("This newspaper's OCR is not ready yet. Wait for the scan to finish.");
      } else if (caught instanceof ApiError && caught.status === 404) {
        setChatError("The deployed backend does not have the newspaper chat endpoint yet. Deploy the latest backend.");
      } else {
        setChatError(caught instanceof Error ? caught.message : "The newspaper assistant could not answer.");
      }
    } finally {
      setChatBusy(false);
    }
  }

  async function readChatAnswer(
    answer: string,
    languageOverride = chatResponseLanguage.toLowerCase().split("-", 1)[0],
    autoPlay = false,
  ) {
    if (!answer.trim()) return;
    const outputLanguage = languageOverride.toLowerCase().split("-", 1)[0];
    setChatError("");
    try {
      const audio = await apiBlob("/ai/text-to-speech", {
        method: "POST",
        body: JSON.stringify({ text: answer.slice(0, 30000), language: outputLanguage }),
      });
      setChatAudioUrl(URL.createObjectURL(audio));
      if (!autoPlay) setNotice("Answer audio is ready below.");
    } catch (caught) {
      const browserVoice = "speechSynthesis" in window
        ? window.speechSynthesis.getVoices().find((voice) =>
            voice.lang.toLowerCase().startsWith(outputLanguage)
          )
        : undefined;
      if (browserVoice) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(answer);
        utterance.lang = outputLanguage;
        utterance.voice = browserVoice;
        utterance.onend = () => setNotice("Answer playback complete.");
        utterance.onerror = () => setChatError("The installed browser voice could not read this answer.");
        window.speechSynthesis.speak(utterance);
        setNotice("Using your device's installed voice for this answer.");
        return;
      }
      setChatError(caught instanceof Error ? caught.message : "Could not create audio for this answer.");
    }
  }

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
      chatMicModeRef.current = false;
      setChatMicListening(false);
      return;
    }
    setTranscribing(true);
    setError("");
    setNotice(chatMicModeRef.current ? "Detecting your spoken language and preparing your newspaper question…" : "Sending your recording for speech recognition…");
    try {
      const extension = mimeType.includes("mp4") ? "m4a" : mimeType.includes("ogg") ? "ogg" : "webm";
      const audioFile = new File([blob], `bharat-voice-recording.${extension}`, { type: mimeType || "audio/webm" });

      if (speechMode === "translate" && !chatMicModeRef.current) {
        const form = new FormData();
        form.append("file", audioFile);
        form.append("source_language", translationSourceLanguage);
        form.append("target_language", translationTargetLanguage);
        const result = await api<SpeechTranslationResult>("/ai/speech-translate", { method: "POST", body: form });
        setSourceTranscript(result.transcript);
        setTranscript(result.translated_text);
        setDetectedSpokenLanguage(result.source_language);
        setDetectedLanguageConfidence(result.language_probability ?? null);
        setProvider(result.provider);
        const confidenceNote = typeof result.language_probability === "number"
          ? ` · ${Math.round(result.language_probability * 100)}% language confidence`
          : "";
        setNotice(`Detected ${speechLanguages.find(item => item.code.toLowerCase().startsWith(result.source_language))?.name ?? result.source_language}${confidenceNote}; translated into ${speechLanguages.find(item => item.code === translationTargetLanguage)?.name ?? translationTargetLanguage}.`);
        return;
      }

      const form = new FormData();
      form.append("file", audioFile);
      const inputLanguage = chatMicModeRef.current
        ? (chatInputLanguage === "auto" ? "unknown" : chatInputLanguage)
        : language === "auto" ? "unknown" : language;
      form.append("language_code", inputLanguage);
      form.append("mode", "transcribe");
      const result = await api<SpeechResult>("/ai/speech-to-text", { method: "POST", body: form });
      setTranscript(result.transcript);
      setSourceTranscript("");
      setDetectedSpokenLanguage(result.language_code || "");
      setDetectedLanguageConfidence(result.language_probability ?? null);
      setProvider(result.provider || "Sarvam Saaras v4");
      if (chatMicModeRef.current && result.transcript.trim()) {
        const detectedLanguage = result.language_code || (chatInputLanguage === "auto" ? "" : chatInputLanguage);
        const detected = detectedLanguage.toLowerCase().split("-", 1)[0] || "";
        setNotice(`Recognized ${speechLanguages.find(item => item.code.toLowerCase().startsWith(detected))?.name ?? detected ?? "your selected language"}. Translating the question when needed and asking your newspaper…`);
        await askNewspaper(result.transcript, detectedLanguage, true);
      } else {
        const detected = result.language_code?.split("-", 1)[0] || "";
        setNotice(result.transcript.trim()
          ? `Transcription complete. ${detected ? `Detected language: ${speechLanguages.find(item => item.code.toLowerCase().startsWith(detected))?.name ?? detected}.` : "Review the transcript before listening."}`
          : "No speech was detected. Try a clearer or slightly longer recording.");
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        setError("Your session has expired. Sign in again, then retry the microphone.");
      } else if (caught instanceof ApiError && caught.status === 404) {
        setError("The deployed backend does not expose this speech endpoint yet. Deploy the latest backend.");
      } else if (caught instanceof ApiError && caught.status === 413) {
        setError("The recording exceeded the upload limit. Please record a shorter clip.");
      } else if (caught instanceof ApiError && caught.status === 503) {
        setError("Speech or translation is not configured on the backend. Check SARVAM_API_KEY in Render.");
      } else {
        setError(caught instanceof Error ? caught.message : "Speech processing failed. Please try again.");
      }
      setNotice("");
    } finally {
      chatMicModeRef.current = false;
      setChatMicListening(false);
      setTranscribing(false);
    }
  }

  async function startRecording() {
    // Guard synchronously so rapid taps cannot open multiple microphone streams
    // while the browser's permission prompt is still pending.
    if (startingRecordingRef.current || recorderRef.current?.state === "recording") return;
    startingRecordingRef.current = true;
    setStartingRecording(true);
    setError("");
    setNotice("");
    setProvider("");
    setAudioUrl("");
    setDetectedLanguageConfidence(null);
    setRecognizedCommand(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      startingRecordingRef.current = false;
      setStartingRecording(false);
      setError("This browser cannot record microphone audio. Open Bharat Voice in the latest Chrome or Edge over HTTPS.");
      chatMicModeRef.current = false;
      setChatMicListening(false);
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
        setChatMicListening(false);
      };
      recorder.onstop = () => {
        const actualMime = recorder.mimeType || chunksRef.current[0]?.type || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: actualMime });
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        setListening(false);
        setChatMicListening(false);
        if (timerRef.current) clearTimeout(timerRef.current);
        void transcribeRecording(blob, actualMime);
      };
      recorder.start(250);
      startingRecordingRef.current = false;
      setStartingRecording(false);
      setListening(true);
      if (chatMicModeRef.current) setChatMicListening(true);
      setNotice(chatMicModeRef.current
        ? "Listening for your newspaper question. Speak naturally in your language, then tap the stop control."
        : "Listening… Speak clearly. Tap the circle again when you are done. It also stops automatically after 25 seconds.");
      timerRef.current = setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 25_000);
    } catch (caught) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      startingRecordingRef.current = false;
      setStartingRecording(false);
      setListening(false);
      setChatMicListening(false);
      chatMicModeRef.current = false;
      const message = caught instanceof Error ? caught.message : "Microphone permission was not granted.";
      setError(message.includes("Permission") || message.includes("denied")
        ? "Microphone access was denied. Allow microphone access for this Vercel site in your browser settings."
        : "Could not start the microphone. Make sure no other app is blocking it and try again.");
    }
  }


  async function startChatRecording() {
    if (chatMicListening || listening) {
      stopRecording();
      return;
    }
    if (!selectedDocument) {
      setChatError("Choose a completed newspaper before asking a voice question.");
      return;
    }
    chatMicModeRef.current = true;
    setChatMicListening(true);
    setChatError("");
    setChatQuestion("");
    await startRecording();
  }

  function startBrowserRecognition() {
    setError("");
    setNotice("");
    setProvider("");
    setAudioUrl("");
    setTranscript("");
    setRecognizedCommand(null);

    if (speechMode === "translate" && translationSourceLanguage === "auto") {
      setError("The browser microphone needs a manually selected source language. Use the main Sarvam microphone for automatic language detection.");
      return;
    }
    if (speechMode === "transcribe" && language === "auto") {
      setError("The browser microphone needs a manually selected input language. Use the main Sarvam microphone for automatic detection.");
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
      recognition.lang = speechMode === "translate" ? translationSourceLanguage : language;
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
          setNotice("Speech captured. Translating it into your selected language…");
          setProvider("Browser speech recognition");
          void api<{ translated_text: string; provider?: string }>("/ai/translate", {
            method: "POST",
            body: JSON.stringify({
              text: spoken,
              source_language: translationSourceLanguage,
              target_language: translationTargetLanguage,
            }),
          }).then((result) => {
            setSourceTranscript(spoken);
            setTranscript(result.translated_text);
            setDetectedSpokenLanguage(translationSourceLanguage);
            setProvider("Browser speech recognition + Sarvam Translate");
            setNotice("Speech translated into your selected language. Review the result before listening.");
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
        ? `Listening with your browser. The captured transcript will be translated into ${speechLanguages.find(item => item.code === translationTargetLanguage)?.name ?? translationTargetLanguage}.`
        : "Using your browser's microphone speech recognition…");
    } catch {
      setListening(false);
      browserRecognitionRef.current = null;
      setError("The browser could not start speech recognition. Check microphone permission and try again.");
    }
  }

  function stopRecording() {
    if (timerRef.current) clearTimeout(timerRef.current);
    setChatMicListening(false);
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
    const outputLanguage = speechMode === "translate"
      ? translationTargetLanguage
      : detectedSpokenLanguage
        ? (detectedSpokenLanguage.includes("-") ? detectedSpokenLanguage : `${detectedSpokenLanguage}-IN`)
        : language === "auto" ? "en-IN" : language;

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
      setNotice("Spelling text character by character with your device's voice.");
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
      const browserVoice = "speechSynthesis" in window
        ? window.speechSynthesis.getVoices().find((voice) =>
            voice.lang.toLowerCase().startsWith(outputLanguage.toLowerCase().split("-")[0])
          )
        : undefined;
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
      setError(caught instanceof Error ? caught.message : "Server text-to-speech could not generate audio. No compatible browser voice is installed.");
      setNotice("");
    }
  }

  function clearTranscript() {
    setTranscript("");
    setSourceTranscript("");
    setDetectedSpokenLanguage("");
    setDetectedLanguageConfidence(null);
    setAudioUrl("");
    setRecognizedCommand(null);
    setError("");
    setNotice("");
    setProvider("");
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  }

  function changeTranslationSource(nextSource: string) {
    clearTranscript();
    setTranslationSourceLanguage(nextSource);
    if (nextSource !== "auto" && nextSource === translationTargetLanguage) {
      const alternative = speechLanguages.find((item) => item.code !== nextSource);
      if (alternative) setTranslationTargetLanguage(alternative.code);
      setNotice("The source and destination must be different. We selected another destination language.");
    }
  }

  function swapTranslationLanguages() {
    if (translationSourceLanguage === "auto") {
      setError("Choose a spoken language manually before swapping the language direction.");
      return;
    }
    const nextSource = translationTargetLanguage;
    const nextTarget = translationSourceLanguage;
    setTranslationSourceLanguage(nextSource);
    setTranslationTargetLanguage(nextTarget);
    clearTranscript();
    setNotice("Translation direction swapped. Speak in the new source language.");
  }

  const selectedLanguage = speechLanguages.find((item) => item.code === language);

  return (
    <>
      <PageTitle
        eyebrow="SPEAK & LISTEN"
        title="Speak in one language. Get it in another."
        subtitle="Translate speech in either direction: English ↔ supported Indian languages and Indian language ↔ Indian language. Review the translated text and listen using a supported server voice or an installed device voice; newspaper Q&A is available separately below."
        action={<StatusPill tone="info">Saaras · Translate · Bulbul</StatusPill>}
      />

      <div className="card voice-panel voice-experience-card">
        <span className="eyebrow">{speechMode === "translate" ? "SPEECH TRANSLATION" : "VOICE TRANSCRIPTION"}</span>
        <div className="mic-orbit">
          <button
            type="button"
            className={`mic-orbit-control ${listening ? "listening" : ""}`}
            aria-label={listening ? "Stop recording" : startingRecording ? "Opening microphone" : "Start voice recording"}
            aria-pressed={listening}
            onClick={listening ? stopRecording : startRecording}
            disabled={transcribing || startingRecording}
          >
            <span className="mic-ring" aria-hidden="true" />
            <span className="mic-ring" aria-hidden="true" />
            <span className="mic-button" aria-hidden="true">
              {listening ? <MicOff size={28} /> : <Mic size={28} />}
            </span>
          </button>
        </div>
        <h2>{startingRecording ? "Connecting to your microphone…" : listening ? "Listening…" : transcribing ? (speechMode === "translate" ? "Transcribing and translating…" : "Transcribing your voice…") : speechMode === "translate" ? "What would you like translated?" : "What would you like to say?"}</h2>
        <p>
          {startingRecording
            ? "Allow microphone access in your browser. Recording will start as soon as permission is granted."
            : listening
              ? "Speak naturally. Tap anywhere inside the circle to stop recording."
              : transcribing
              ? speechMode === "translate"
                ? "Your speech is being recognised, then translated into your chosen destination language."
                : "Your recording is being transcribed securely through your configured speech provider."
              : speechMode === "translate"
                ? "Tap the circle to start recording, then tap it again to stop. Choose your destination language; BharatVoice will identify supported spoken languages automatically. Clips stop after 25 seconds."
                : "Tap the circle to start recording, then tap it again to stop. You can edit the transcript, run a navigation command, or listen with text-to-speech. Clips stop after 25 seconds."}
        </p>

        <div className="voice-language-control">
          {speechMode === "transcribe" && <>
            <label className="form-label" htmlFor="voice-language">Spoken language</label>
            <select id="voice-language" className="field" value={language} disabled={startingRecording || listening || transcribing} onChange={(event) => {setLanguage(event.target.value);setDetectedSpokenLanguage("");setDetectedLanguageConfidence(null);}}>
              <option value="auto">Auto-detect spoken language</option>
              {speechLanguages.map((item) => (
                <option key={item.code} value={item.code}>{speechLanguageOptionLabel(item, true)}</option>
              ))}
            </select>
            <small>{language==="auto" ? "Saaras v4 will identify the language from your recording. You can also choose a language manually." : selectedLanguage?.tts ? "Saaras transcription and Bulbul audio are configured for this language." : "Speech transcription is available; natural server voice may not be. Your device voice will be used when available."}</small>
          </>}
          <label className="form-label" htmlFor="speech-mode">Voice task</label>
          <select id="speech-mode" className="field" value={speechMode} disabled={startingRecording || listening || transcribing} onChange={(event) => {setSpeechMode(event.target.value as "transcribe" | "translate");setTranscript("");setSourceTranscript("");setDetectedSpokenLanguage("");setAudioUrl("");setRecognizedCommand(null);setError("");setNotice("");}}>
            <option value="transcribe">Transcribe in the original language</option>
            <option value="translate">Translate speech into a language you choose</option>
          </select>
          {speechMode === "translate" && <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(190px,1fr))",gap:10,marginTop:8}}>
            <div>
              <label className="form-label" htmlFor="translation-source">I will speak in</label>
              <select id="translation-source" className="field" value={translationSourceLanguage} disabled={startingRecording||listening||transcribing} onChange={event=>changeTranslationSource(event.target.value)}>
                <option value="auto">Auto-detect my language</option>
                {speechLanguages.map(item=><option key={item.code} value={item.code}>{speechLanguageOptionLabel(item)}</option>)}
              </select>
            </div>
            <div>
              <label className="form-label" htmlFor="translation-target">Translate into</label>
              <select id="translation-target" className="field" value={translationTargetLanguage} disabled={startingRecording||listening||transcribing} onChange={event=>{setTranslationTargetLanguage(event.target.value);clearTranscript();}}>
                {speechLanguages.map(item=><option key={item.code} value={item.code} disabled={translationSourceLanguage !== "auto" && item.code === translationSourceLanguage}>{speechLanguageOptionLabel(item)}</option>)}
              </select>
            </div>
            <div style={{display:"flex",alignItems:"end"}}>
              <button type="button" className="btn btn-secondary" onClick={swapTranslationLanguages} disabled={startingRecording||listening||transcribing||translationSourceLanguage==="auto"} title={translationSourceLanguage==="auto" ? "Choose a spoken language to swap direction" : "Swap spoken and destination languages"}>
                <ArrowLeftRight size={15}/> Swap languages
              </button>
            </div>
          </div>}
          {speechMode === "translate" && <small>
            Translation is bidirectional: English ↔ Indian languages and Indian language ↔ Indian language (for example, English → Assamese, Manipuri → Bengali, or Tamil → Hindi). Saaras recognises supported spoken languages; Sarvam Translate handles the selected source-to-target direction. Playback uses Bulbul only for its 11 supported languages, otherwise an installed device voice is attempted.
          </small>}
          <small className="field-help" style={{display:"block",marginTop:8}}>
            Tribal-language coverage: the connected Saaras recognizer includes Bodo and Santali. The remaining focus languages and their integration status are: {researchLanguages.map((item) => item.label).join("; ")}. SraVaani 1.0 is a separate model that may add Gondi, Garo and Kokborok after backend integration and speaker-based testing.
          </small>
        </div>

        {sourceTranscript && speechMode==="translate" && <div className="field-help" style={{width:"min(100%,620px)",marginTop:12,textAlign:"left"}}>
          **Recognised speech** · {speechLanguages.find(item=>item.code.toLowerCase().startsWith(detectedSpokenLanguage.toLowerCase().split("-")[0]))?.name ?? detectedSpokenLanguage}{typeof detectedLanguageConfidence === "number" ? ` · ${Math.round(detectedLanguageConfidence * 100)}% confidence` : ""}
          <p style={{whiteSpace:"pre-wrap",margin:"5px 0"}}>{sourceTranscript}</p>
        </div>}
        {detectedSpokenLanguage && speechMode==="transcribe" && <div className="field-help">Detected language: {speechLanguages.find(item=>item.code.toLowerCase().startsWith(detectedSpokenLanguage.toLowerCase().split("-")[0]))?.name ?? detectedSpokenLanguage}{typeof detectedLanguageConfidence === "number" ? ` · ${Math.round(detectedLanguageConfidence * 100)}% confidence` : ""}{typeof detectedLanguageConfidence === "number" && detectedLanguageConfidence < 0.7 ? " · Please verify the transcript; language detection is uncertain." : ""}</div>}
        {speechMode === "translate" && <label className="form-label" htmlFor="voice-translation-output" style={{display:"block",textAlign:"left",width:"min(100%,620px)",margin:"14px auto 6px"}}>
          Translation output · {speechLanguages.find(item=>item.code===translationTargetLanguage)?.name ?? translationTargetLanguage}
        </label>}
        <textarea
          id="voice-translation-output"
          className="transcript-box"
          aria-label={speechMode==="translate"?"Translated speech":"Voice transcript"}
          placeholder={speechMode==="translate" ? "Your translated text will appear here. You can edit it before listening…" : "Your transcription will appear here. You can edit it before listening…"}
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
            <Volume2 size={15} /> {playbackMode === "spell" ? "Spell text out" : speechMode === "translate" ? "Listen to translation" : "Read transcript aloud"}
          </button>
          <button
            className="btn btn-secondary"
            onClick={startBrowserRecognition}
            disabled={listening || transcribing || (speechMode === "translate" && translationSourceLanguage === "auto") || (speechMode === "transcribe" && language === "auto")}
            title={speechMode === "translate" ? "Browser fallback requires a manually selected spoken language; the main Sarvam microphone supports auto-detection." : "Browser fallback requires a manually selected input language; the main Sarvam microphone supports auto-detection."}
          >
            Use browser microphone instead
          </button>
        </div>

        {audioUrl && <div className="voice-audio-player"><AudioLines size={17} /><div><strong>Audio ready</strong><audio ref={audioRef} controls preload="auto" src={audioUrl} onPlay={() => setNotice("Playing generated speech audio.")} onEnded={() => setNotice("Playback complete.")} onError={() => setError("The generated audio could not be played. Try again or check the backend TTS service.")}>Your browser does not support audio playback.</audio></div></div>}
        {provider && <div className="voice-provider"><CheckCircle2 size={14} /> Last service: {provider}</div>}
        {notice && <div className="alert alert-info voice-feedback" role="status">{notice}</div>}
        {error && <div className="alert alert-danger voice-feedback" role="alert">{error}</div>}
      </div>

      <section className="card" style={{ marginTop: 16, padding: 18 }}>
        <div className="section-head" style={{ marginBottom: 12 }}>
          <div>
            <span className="eyebrow">ASK & UNDERSTAND</span>
            <h2 style={{ margin: "5px 0" }}>Chat with your newspaper</h2>
            <p>Ask follow-up questions about a scanned article. Answers use retrieved passages from your upload and include page references where available.</p>
          </div>
          <StatusPill tone="info">Voice Edition · AI</StatusPill>
        </div>
        <label className="form-label" htmlFor="news-chat-document">Your newspaper</label>
        <select id="news-chat-document" className="field" value={selectedDocument} onChange={(event) => {setSelectedDocument(event.target.value);setChatMessages([]);setChatError("");setChatAudioUrl("");}} disabled={chatBusy || documents.length===0}>
          <option value="">Choose a completed newspaper…</option>
          {documents.map((item) => <option key={item.id} value={item.id}>{item.original_filename}</option>)}
        </select>
        <small className="field-help">Only your completed uploads are available. Questions are answered from that newspaper, not from live web news.</small>
        <button type="button" className="reader-action" style={{marginTop:8}} onClick={()=>router.push("/reader?document="+encodeURIComponent(selectedDocument))} disabled={!selectedDocument||chatBusy}><Sparkles size={13}/> Open this newspaper in the AI News Desk (filters ads)</button>
        <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(190px,1fr))",gap:10,marginTop:12}}>
          <div>
            <label className="form-label" htmlFor="news-chat-input-language">Spoken question language</label>
            <select id="news-chat-input-language" className="field" value={chatInputLanguage} onChange={(event)=>setChatInputLanguage(event.target.value)} disabled={chatBusy||chatMicListening||transcribing}>
              <option value="auto">Auto-detect spoken language</option>
              {speechLanguages.map((item)=><option key={item.code} value={item.code}>{speechLanguageOptionLabel(item)}</option>)}
            </select>
            <small className="field-help">Choose the language you will speak, or let Saaras v4 detect it automatically. Northeast-language recognition includes Assamese, Bodo and Manipuri; Santali is also supported. The answer-language menu is limited by the current Sarvam-105B model coverage.</small>
          </div>
          <div>
            <label className="form-label" htmlFor="news-chat-response-language">Answer language</label>
            <select id="news-chat-response-language" className="field" value={chatResponseLanguage} onChange={(event)=>setChatResponseLanguage(event.target.value)} disabled={chatBusy}>
          {speechLanguages.filter((item)=>item.tts && CHAT_RESPONSE_LANGUAGES.has(item.code.toLowerCase().split("-",1)[0])).map((item)=><option key={item.code} value={item.code}>{speechLanguageOptionLabel(item)}</option>)}
            </select>
            <small className="field-help">The answer language is independent of the spoken question language. The current Sarvam-105B and Bulbul v3 voice workflows support 11 languages; other answer languages need a separately evaluated language-model and speech route.</small>
          </div>
        </div>
        {chatMessages.length>0 && <div style={{ display:"grid", gap:10, margin:"16px 0" }}>
          {chatMessages.map((message,index) => <div key={index} style={{ justifySelf:message.role==="user"?"end":"stretch", maxWidth:message.role==="user"?"88%":"100%", padding:12, borderRadius:12, background:message.role==="user"?"var(--surface-2)":"var(--surface)", border:"1px solid var(--line)" }}>
            <strong style={{ fontSize:11, color:"var(--muted)" }}>{message.role==="user"?"YOU":"BHARATVOICE"}</strong>
            <p style={{ margin:"6px 0 0", whiteSpace:"pre-wrap", lineHeight:1.7, fontSize:13 }}>{message.content}</p>
            {message.role==="assistant" && message.languageNote && <small className="field-help" style={{display:"block",marginTop:7}}>{message.languageNote}</small>}
            {message.role==="assistant" && message.sources && (() => {
              const cited = new Set(Array.from(message.content.matchAll(/\[S(\d+)\]/g), (match) => Number(match[1])));
              const sources = message.sources.filter((source) => cited.has(source.reference_id));
              return sources.length>0 ? <div style={{ marginTop:10, display:"grid", gap:7 }}>
                {sources.map((source) => <div key={source.reference_id} style={{ padding:"8px 10px", borderRadius:8, background:"var(--surface-2)", fontSize:11, lineHeight:1.6 }}>
                  <strong>[S{source.reference_id}] {source.page_number ? `· Page ${source.page_number}` : "· Newspaper passage"}</strong>
                  <div>{source.excerpt}</div>
                </div>)}
              </div> : null;
            })()}
            {message.role==="assistant" && <button type="button" className="reader-action" style={{ marginTop:8 }} onClick={() => void readChatAnswer(message.content,message.responseLanguage ?? chatResponseLanguage.toLowerCase().split("-",1)[0])} disabled={chatBusy || !speechLanguages.find((item) => item.code.toLowerCase().startsWith((message.responseLanguage ?? chatResponseLanguage).toLowerCase().split("-",1)[0]))?.tts}><Volume2 size={13}/> Read this answer aloud</button>}
          </div>)}
        </div>}
        <div style={{ display:"flex", gap:7, flexWrap:"wrap", marginTop:14, marginBottom:8 }}>
          {["Who is involved?","What are the key dates and figures?","What remains unclear?","Explain the main event simply."].map((prompt) => <button key={prompt} type="button" className="reader-action" onClick={()=>{setChatQuestion(prompt);setChatError("");}} disabled={chatBusy}>{prompt}</button>)}
        </div>
        <label className="form-label" htmlFor="news-chat-question">Ask about the article</label>
        <textarea id="news-chat-question" className="field" rows={3} value={chatQuestion} onChange={(event)=>setChatQuestion(event.target.value)} placeholder="Who made the announcement? What happened next? What dates or figures are mentioned?" disabled={chatBusy}/>
        <div className="voice-action-row" style={{ justifyContent:"space-between", marginTop:10, flexWrap:"wrap" }}>
          <button type="button" className="btn btn-secondary" onClick={()=>void startChatRecording()} disabled={chatBusy||transcribing||startingRecording||(!chatMicListening&&listening)||!selectedDocument}>
            {chatMicListening?<><MicOff size={15}/> Stop voice question</>:<><Mic size={15}/> Ask by voice</>}
          </button>
          <div style={{ display:"flex", gap:8, flexWrap:"wrap" }}>
            {transcript.trim() && <button type="button" className="btn btn-secondary" disabled={chatBusy} onClick={()=>{setChatQuestion(transcript);setChatError("");}}>Use latest transcript</button>}
            {chatMessages.length>0 && <button type="button" className="btn btn-secondary" onClick={()=>{setChatMessages([]);setChatAudioUrl("");setChatError("");}} disabled={chatBusy}>New chat</button>}
            <button type="button" className="btn btn-primary" onClick={()=>void askNewspaper()} disabled={chatBusy||!selectedDocument||!chatQuestion.trim()||!CHAT_RESPONSE_LANGUAGES.has(chatResponseLanguage.toLowerCase().split("-",1)[0])}>
              {chatBusy?"Thinking…":"Ask BharatVoice"}
            </button>
          </div>
        </div>
        {chatMicListening && <div className="alert alert-info voice-feedback" role="status">Listening for your newspaper question. Speak in the selected input language (or use auto-detect), then tap Stop. BharatVoice will answer in your independently selected answer language and generate speech in that language.</div>}
        {chatDetectedLanguage && <small className="field-help">Last detected chat language: {speechLanguages.find(item=>item.code.toLowerCase().startsWith(chatDetectedLanguage.toLowerCase().split("-")[0]))?.name ?? chatDetectedLanguage}</small>}
        {chatModel && <div className="voice-provider" style={{ marginTop:10 }}><CheckCircle2 size={14}/> Assistant model: {chatModel}</div>}
        {chatAudioUrl && <div className="voice-audio-player" style={{ marginTop:10 }}><AudioLines size={17}/><div><strong>Assistant answer audio</strong><audio ref={chatAudioRef} controls preload="auto" src={chatAudioUrl} style={{ width:"100%" }}>Your browser does not support audio playback.</audio></div></div>}
        {chatError && <div className="alert alert-danger voice-feedback" role="alert" style={{ marginTop:10 }}>{chatError}</div>}
      </section>

      <div className="alert alert-info voice-info-note" style={{ marginTop: 15 }}>
        <ShieldCheck size={14} style={{ display: "inline", verticalAlign: "middle", marginRight: 6 }} />
        Microphone access starts only after you press the button. Short clips (up to 25 seconds) are sent to Sarvam for language detection, transcription or translation from your selected source language into your selected target language. A browser speech-recognition fallback is available when you choose a source language manually. English navigation commands include “open dashboard”, “scan a newspaper”, “open reader”, “open languages”, “open history” and “open settings”. Saaras v4 supports all 22 scheduled Indian languages plus English, including the Northeast languages Assamese, Bodo and Manipuri. Sarvam Translate supports bidirectional text translation across the same language set. Bulbul v3 voice output is limited to 11 languages, so BharatVoice attempts an installed device voice for other languages. Gondi, Mundari, Khasi, Garo and Kokborok remain research-only for speech and translation because no validated provider route is integrated for them.
        <Sparkles size={13} style={{ display: "inline", verticalAlign: "middle", marginLeft: 6 }} />
      </div>
    </>
  );
}
