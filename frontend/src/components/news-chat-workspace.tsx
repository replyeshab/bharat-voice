"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowUp, AudioLines, BookOpenText, CheckCircle2, FileText, LoaderCircle,
  Mic, MicOff, Plus, ShieldCheck, Sparkles, Volume2, X,
} from "lucide-react";
import { ApiError, api, apiBlob, type DocumentRecord } from "@/lib/api";

type ChatSource = {
  reference_id: number;
  document_id: string | null;
  document_name: string | null;
  page_number: number | null;
  excerpt: string;
};
type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
  claimsVerified?: boolean;
  responseLanguage?: string;
  languageNote?: string;
};
type ChatResult = {
  answer: string;
  sources: ChatSource[];
  model: string;
  grounded: boolean;
  claims_verified: boolean;
  response_language: string;
};
type SpeechResult = { transcript: string; language_code?: string | null; provider?: string };
type PageRange = { first: number; last: number };

const responseLanguages = [
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "हिन्दी · Hindi" },
  { code: "bn-IN", label: "বাংলা · Bengali" },
  { code: "mr-IN", label: "मराठी · Marathi" },
  { code: "te-IN", label: "తెలుగు · Telugu" },
  { code: "ta-IN", label: "தமிழ் · Tamil" },
  { code: "gu-IN", label: "ગુજરાતી · Gujarati" },
  { code: "kn-IN", label: "ಕನ್ನಡ · Kannada" },
  { code: "ml-IN", label: "മലയാളം · Malayalam" },
  { code: "or-IN", label: "ଓଡ଼ିଆ · Odia" },
  { code: "pa-IN", label: "ਪੰਜਾਬੀ · Punjabi" },
];
const inputLanguages = [
  { code: "auto", label: "Auto-detect" },
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "Hindi" },
  { code: "bn-IN", label: "Bengali" },
  { code: "mr-IN", label: "Marathi" },
  { code: "te-IN", label: "Telugu" },
  { code: "ta-IN", label: "Tamil" },
  { code: "gu-IN", label: "Gujarati" },
  { code: "kn-IN", label: "Kannada" },
  { code: "ml-IN", label: "Malayalam" },
  { code: "or-IN", label: "Odia" },
  { code: "pa-IN", label: "Punjabi" },
];

export function NewsChatWorkspace({ mode = "qa" }: { mode?: "qa" | "voice" }) {
  const isVoice = false;
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [ranges, setRanges] = useState<Record<string, PageRange>>({});
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [question, setQuestion] = useState("");
  const [inputLanguage, setInputLanguage] = useState("auto");
  const [responseLanguage, setResponseLanguage] = useState("en-IN");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [answerAudioUrl, setAnswerAudioUrl] = useState("");
  const [assistantModel, setAssistantModel] = useState("");
  const [detectedLanguage, setDetectedLanguage] = useState("");
  const [transcriptPreview, setTranscriptPreview] = useState("");
  const [documentsOpen, setDocumentsOpen] = useState(true);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const selectedIdsRef = useRef<string[]>([]);

  const selectedCount = selectedIds.length;

  useEffect(() => {
    selectedIdsRef.current = selectedIds;
  }, [selectedIds]);

  useEffect(() => {
    let active = true;
    api<DocumentRecord[]>("/documents?limit=100")
      .then((rows) => {
        if (!active) return;
        const ready = rows.filter((item) => item.status === "completed");
        setDocuments(ready);
        setSelectedIds(ready[0] ? [ready[0].id] : []);
        setRanges(Object.fromEntries(ready.map((item) => [
          item.id,
          { first: 1, last: item.page_count ?? 1 },
        ])));
      })
      .catch((caught) => {
        if (active) setError(caught instanceof Error ? caught.message : "Could not load your newspapers.");
      })
      .finally(() => {
        if (active) setDocumentsLoading(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!answerAudioUrl || !audioRef.current) return;
    void audioRef.current.play().catch(() => {
      setNotice("Your answer audio is ready. Press play to listen.");
    });
  }, [answerAudioUrl]);

  useEffect(() => {
    return () => {
      if (answerAudioUrl) URL.revokeObjectURL(answerAudioUrl);
    };
  }, [answerAudioUrl]);

  useEffect(() => {
    return () => {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      if (recorderRef.current?.state === "recording") recorderRef.current.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function toggleDocument(id: string, checked: boolean) {
    if (checked && !selectedIds.includes(id) && selectedIds.length >= 5) {
      setError("You can compare up to five newspapers in one conversation.");
      return;
    }
    setError("");
    setNotice("");
    setAnswerAudioUrl("");
    setMessages([]);
    setSelectedIds((current) => checked
      ? current.includes(id) ? current : [...current, id]
      : current.filter((value) => value !== id));
  }

  function updateRange(id: string, edge: "first" | "last", value: number) {
    const pageCount = documents.find((item) => item.id === id)?.page_count ?? 1;
    const page = Math.min(pageCount, Math.max(1, Number.isFinite(value) ? value : 1));
    setRanges((current) => {
      const range = current[id] ?? { first: 1, last: pageCount };
      return {
        ...current,
        [id]: edge === "first"
          ? { first: page, last: Math.max(page, range.last) }
          : { first: Math.min(range.first, page), last: page },
      };
    });
  }

  async function speakAnswer(answer: string, language: string, autoplay = true) {
    if (!answer.trim()) return;
    setError("");
    try {
      const blob = await apiBlob("/ai/text-to-speech", {
        method: "POST",
        body: JSON.stringify({ text: answer.slice(0, 30000), language: language.toLowerCase().split("-", 1)[0] }),
      });
      setAnswerAudioUrl(URL.createObjectURL(blob));
      if (!autoplay) setNotice("Answer audio is ready below.");
    } catch (caught) {
      const baseLanguage = language.toLowerCase().split("-", 1)[0];
      const browserVoice = "speechSynthesis" in window
        ? window.speechSynthesis.getVoices().find((voice) => voice.lang.toLowerCase().startsWith(baseLanguage))
        : undefined;
      if (browserVoice) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(answer);
        utterance.lang = language;
        utterance.voice = browserVoice;
        window.speechSynthesis.speak(utterance);
        setNotice("Using a voice installed on your device.");
      } else {
        setError(caught instanceof Error ? caught.message : "Could not generate answer audio.");
      }
    }
  }

  async function askQuestion(value: string, spokenLanguage?: string | null, speakReply = false) {
    const prompt = value.trim();
    const ids = selectedIdsRef.current;
    if (!ids.length) {
      setError("Select at least one completed newspaper before asking a question.");
      return;
    }
    if (!prompt) {
      setError("Write or speak a question about the selected newspaper.");
      return;
    }
    const answerCode = responseLanguage.toLowerCase().split("-", 1)[0];
    if (!responseLanguages.some((item) => item.code.toLowerCase().startsWith(answerCode))) {
      setError("Choose a supported answer language.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    setTranscriptPreview(spokenLanguage ? prompt : "");
    setAnswerAudioUrl("");
    try {
      const result = await api<ChatResult>("/ai/news-chat", {
        method: "POST",
        body: JSON.stringify({
          document_id: ids[0],
          document_ids: ids,
          page_ranges: ids.map((documentId) => ({
            document_id: documentId,
            first_page: ranges[documentId]?.first ?? 1,
            last_page: ranges[documentId]?.last ?? (documents.find((item) => item.id === documentId)?.page_count ?? 1),
          })),
          question: prompt,
          response_language: answerCode,
          detected_language: speakReply ? spokenLanguage ?? undefined : undefined,
          history: messages.slice(-6).map(({ role, content }) => ({ role, content })),
        }),
      });
      const finalLanguage = result.response_language || answerCode;
      const detected = spokenLanguage?.toLowerCase().split("-", 1)[0];
      const languageName = (code: string) => inputLanguages.find((item) => item.code.toLowerCase().startsWith(code))?.label ?? code;
      const languageNote = detected && detected !== finalLanguage
        ? "Spoken input: " + languageName(detected) + " · Reply language: " + languageName(finalLanguage) + "."
        : undefined;
      setMessages((current) => [
        ...current,
        { role: "user", content: prompt },
        {
          role: "assistant",
          content: result.answer,
          sources: result.sources,
          claimsVerified: result.claims_verified,
          responseLanguage: finalLanguage,
          languageNote,
        },
      ]);
      setAssistantModel(result.model);
      setDetectedLanguage(spokenLanguage || "");
      setQuestion("");
      setTranscriptPreview("");
      if (speakReply) await speakAnswer(result.answer, finalLanguage, true);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 503) {
        setError("The newspaper assistant needs its configured language-model provider on the backend.");
      } else if (caught instanceof ApiError && caught.status === 409) {
        setError("This newspaper is not ready yet. Wait until its scan has finished.");
      } else if (caught instanceof ApiError && caught.status === 404) {
        setError("The deployed backend does not expose the newspaper Q&A endpoint yet.");
      } else {
        setError(caught instanceof Error ? caught.message : "The newspaper assistant could not answer.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function transcribeAndAsk(blob: Blob, mimeType: string) {
    if (!blob.size) {
      setError("No audio was captured. Check microphone permission and try again.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("Recognising your question…");
    try {
      const normalizedMime = (mimeType || "audio/webm").split(";", 1)[0].trim().toLowerCase() || "audio/webm";
      const extension = normalizedMime.includes("mp4") ? "m4a" : normalizedMime.includes("ogg") ? "ogg" : "webm";
      const file = new File([blob], "bharat-voice-question." + extension, { type: normalizedMime });
      const form = new FormData();
      form.append("file", file);
      form.append("language_code", inputLanguage === "auto" ? "unknown" : inputLanguage);
      form.append("mode", "transcribe");
      form.append("speech_provider", "auto");
      const transcript = await api<SpeechResult>("/ai/speech-to-text", { method: "POST", body: form });
      setBusy(false);
      setNotice("Question recognised. Finding the answer in your selected pages…");
      await askQuestion(transcript.transcript, transcript.language_code, true);
    } catch (caught) {
      setBusy(false);
      if (caught instanceof ApiError && caught.status === 401) {
        setError("Your session expired. Sign in again before using the microphone.");
      } else if (caught instanceof ApiError && caught.status === 503) {
        setError("Speech recognition is not configured on the backend.");
      } else {
        setError(caught instanceof Error ? caught.message : "Could not recognise your spoken question.");
      }
      setNotice("");
    }
  }

  async function toggleRecording() {
    if (busy || starting) return;
    if (listening) {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      recorderRef.current?.stop();
      return;
    }
    if (!selectedIdsRef.current.length) {
      setError("Select a completed newspaper before starting voice chat.");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser cannot record audio. Open Bharat Voice in a recent browser over HTTPS.");
      return;
    }
    setStarting(true);
    setError("");
    setNotice("Requesting microphone access…");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;
      chunksRef.current = [];
      const preferred = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = preferred ? new MediaRecorder(stream, { mimeType: preferred }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        setListening(false);
        setError("The browser could not record audio. Check microphone permissions and retry.");
      };
      recorder.onstop = () => {
        const actualMime = recorder.mimeType || chunksRef.current[0]?.type || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: actualMime });
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        setListening(false);
        if (timeoutRef.current) clearTimeout(timeoutRef.current);
        void transcribeAndAsk(blob, actualMime);
      };
      recorder.start(250);
      setStarting(false);
      setListening(true);
      setNotice("Listening. Speak naturally, then tap the orb to finish.");
      timeoutRef.current = setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 25000);
    } catch (caught) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      setStarting(false);
      setListening(false);
      const message = caught instanceof Error ? caught.message : "Microphone permission was not granted.";
      setError(message.toLowerCase().includes("denied") || message.toLowerCase().includes("permission")
        ? "Microphone access was denied. Allow it for this site in your browser settings."
        : "Could not start the microphone. Close other recording apps and try again.");
      setNotice("");
    }
  }

  function startNewChat() {
    setMessages([]);
    setQuestion("");
    setError("");
    setNotice("");
    setAnswerAudioUrl("");
    setAssistantModel("");
    setTranscriptPreview("");
    setDetectedLanguage("");
  }

  const prompts = [
    "Summarise the main story in simple language",
    "Who is involved and what did they say?",
    "What dates, places or figures are mentioned?",
    "What details are still unclear?",
  ];

  return (
    <div className={"news-chat-page " + (isVoice ? "news-chat-page--voice" : "news-chat-page--qa")}>
      <motion.header
        className="chat-page-header"
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
      >
        <div>
          <div className="product-eyebrow"><span /> {isVoice ? "BHARAT VOICE · VOICE DESK" : "BHARAT VOICE · DOCUMENT INTELLIGENCE"}</div>
          <h1>{isVoice ? "Talk to your newspaper." : "Ask what matters."}</h1>
          <p>{isVoice
            ? "Ask a question out loud. Bharat Voice will find the relevant pages and read the answer back."
            : "A grounded conversation with the newspapers you choose. Every answer stays tied to the selected pages."}</p>
        </div>
        <div className="chat-header-actions">
          <Link href="/scan" className="chat-add-source"><Plus size={16} /> Add newspaper</Link>
          <button className="chat-reset" onClick={startNewChat} disabled={!messages.length || busy}>New conversation</button>
        </div>
      </motion.header>

      {isVoice ? (
        <div className="voice-chat-layout">
          <motion.section
            className="voice-chat-stage"
            initial={{ opacity: 0, scale: 0.985 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.55, delay: 0.08 }}
          >
            <div className="voice-stage-topline">
              <span><span className="voice-live-dot" /> PRIVATE VOICE SESSION</span>
              <span>UP TO 25 SECONDS PER TURN</span>
            </div>
            <div className={"voice-orb-scene " + (listening ? "is-listening" : busy ? "is-thinking" : "")}>
              <motion.div
                className="voice-orb-halo voice-orb-halo--outer"
                animate={{ rotate: 360, scale: listening ? [1, 1.09, 1] : [1, 1.025, 1] }}
                transition={{ rotate: { duration: 28, repeat: Infinity, ease: "linear" }, scale: { duration: listening ? 1.3 : 3.5, repeat: Infinity, ease: "easeInOut" } }}
              />
              <motion.div
                className="voice-orb-halo voice-orb-halo--inner"
                animate={{ rotate: -360, scale: listening ? [0.96, 1.04, 0.96] : [1, 1.015, 1] }}
                transition={{ rotate: { duration: 19, repeat: Infinity, ease: "linear" }, scale: { duration: 2.7, repeat: Infinity, ease: "easeInOut" } }}
              />
              <motion.button
                type="button"
                className={"voice-orb-button " + (listening ? "is-listening" : "")}
                onClick={() => void toggleRecording()}
                disabled={busy || starting}
                whileHover={{ scale: 1.045 }}
                whileTap={{ scale: 0.94 }}
                aria-label={listening ? "Stop recording and ask your question" : "Start voice chat"}
              >
                <motion.span
                  className="voice-orb-core"
                  animate={{ scale: listening ? [1, 1.09, 1] : busy ? [1, 0.96, 1] : [1, 1.025, 1] }}
                  transition={{ duration: listening ? 1.15 : 2.8, repeat: Infinity, ease: "easeInOut" }}
                />
                <span className="voice-orb-glint" />
                {starting || busy ? <LoaderCircle className="voice-orb-icon voice-orb-spin" size={27} /> : listening ? <MicOff className="voice-orb-icon" size={27} /> : <Mic className="voice-orb-icon" size={27} />}
              </motion.button>
            </div>
            <AnimatePresence mode="wait">
              <motion.div
                key={listening ? "listening" : busy ? "thinking" : starting ? "starting" : "ready"}
                className="voice-state-copy"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.22 }}
              >
                <span>{starting ? "CONNECTING" : listening ? "I’M LISTENING" : busy ? "WORKING THROUGH THE PAGES" : "READY WHEN YOU ARE"}</span>
                <h2>{starting ? "Opening your microphone…" : listening ? "Go ahead. I’m here." : busy ? "Finding the answer." : "What would you like to know?"}</h2>
                <p>{starting
                  ? "Your browser will ask for microphone permission."
                  : listening
                    ? "Speak naturally. Tap the orb again when you’re finished."
                    : busy
                      ? "Searching only the newspapers and page ranges selected for this session."
                      : "Tap the orb, ask your question, and I’ll respond with page references and a spoken answer."}</p>
              </motion.div>
            </AnimatePresence>
            {transcriptPreview && <div className="voice-transcript-preview"><span>HEARD YOU SAY</span><p>{transcriptPreview}</p></div>}
            {detectedLanguage && <div className="voice-detected-language">Last detected: {inputLanguages.find((item) => item.code.toLowerCase().startsWith(detectedLanguage.toLowerCase().split("-", 1)[0]))?.label ?? detectedLanguage}</div>}
            <div className="voice-stage-controls">
              <label>
                <span>Spoken language</span>
                <select value={inputLanguage} onChange={(event) => setInputLanguage(event.target.value)} disabled={listening || busy || starting}>
                  {inputLanguages.map((item) => <option value={item.code} key={item.code}>{item.label}</option>)}
                </select>
              </label>
              <label>
                <span>Answer language</span>
                <select value={responseLanguage} onChange={(event) => setResponseLanguage(event.target.value)} disabled={busy || listening}>
                  {responseLanguages.map((item) => <option value={item.code} key={item.code}>{item.label}</option>)}
                </select>
              </label>
            </div>
            {notice && <div className="voice-stage-notice" role="status">{notice}</div>}
            {error && <div className="voice-stage-error" role="alert">{error}</div>}
          </motion.section>
          <aside className="voice-chat-side">
            <DocumentPicker
              documents={documents}
              selectedIds={selectedIds}
              ranges={ranges}
              loading={documentsLoading}
              disabled={busy || listening || starting}
              open={documentsOpen}
              onOpenChange={setDocumentsOpen}
              onToggle={toggleDocument}
              onRange={updateRange}
            />
            <div className="voice-side-note"><ShieldCheck size={17} /><div><strong>Grounded, not guessed.</strong><p>Answers are generated from the selected newspaper passages. Bharat Voice does not search the live web in this conversation.</p></div></div>
          </aside>
        </div>
      ) : (
        <div className="qa-layout">
          <section className="qa-conversation-card">
            <div className="qa-conversation-top">
              <div><span className="qa-session-dot" /> DOCUMENT-GROUNDED SESSION</div>
              <span>{selectedCount} {selectedCount === 1 ? "SOURCE" : "SOURCES"} SELECTED</span>
            </div>
            <div className="qa-message-list">
              {messages.length === 0 ? (
                <motion.div className="qa-empty-state" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}>
                  <div className="qa-empty-mark"><BookOpenText size={24} /></div>
                  <span>YOUR READING DESK IS READY</span>
                  <h2>Curiosity is a good place to start.</h2>
                  <p>Select a newspaper, then ask about its people, events, figures or anything that needs a little more context.</p>
                  <div className="qa-prompt-grid">
                    {prompts.map((prompt, index) => (
                      <motion.button key={prompt} type="button" onClick={() => setQuestion(prompt)} whileHover={{ y: -3 }} whileTap={{ scale: 0.98 }}>
                        <span>0{index + 1}</span>{prompt}<ArrowUp size={14} />
                      </motion.button>
                    ))}
                  </div>
                </motion.div>
              ) : (
                <AnimatePresence initial={false}>
                  {messages.map((message, index) => <ChatMessageBubble
                    key={index}
                    message={message}
                    onRead={(text, language) => void speakAnswer(text, language, true)}
                    busy={busy}
                  />)}
                </AnimatePresence>
              )}
              {busy && <motion.div className="qa-thinking" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}><span /><span /><span /> Finding the right passages…</motion.div>}
            </div>
            {assistantModel && <div className="qa-model-note"><Sparkles size={13} /> {assistantModel} · Answers are grounded in retrieved pages</div>}
            <div className="qa-composer">
              <div className="qa-composer-top"><span>ASK YOUR NEWSPAPER</span><span>Enter to send · Shift + Enter for a new line</span></div>
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void askQuestion(question); } }}
                placeholder="What happened in this story, and why does it matter?"
                rows={3}
                disabled={busy || !selectedCount}
              />
              <div className="qa-composer-bottom">
                <span><ShieldCheck size={14} /> Your answer will include source references</span>
                <div className="qa-composer-actions"><button className="qa-mic-action" type="button" onClick={() => void toggleRecording()} disabled={busy || starting || !selectedCount} aria-label={listening ? "Stop voice question" : "Ask by voice"} title={listening ? "Stop recording" : "Ask by voice"}>{starting || busy ? <LoaderCircle className="voice-orb-spin" size={16} /> : listening ? <MicOff size={16} /> : <Mic size={16} />}<span>{listening ? "Stop" : "Voice"}</span></button><button type="button" onClick={() => void askQuestion(question)} disabled={busy || !question.trim() || !selectedCount}>
                  {busy ? <LoaderCircle className="voice-orb-spin" size={16} /> : <ArrowUp size={16} />}
                  <span>{busy ? "Thinking" : "Send question"}</span>
                </button></div>
              </div>
            </div>
            {error && <div className="qa-inline-error" role="alert">{error}</div>}
            {answerAudioUrl && <div className="qa-answer-player"><AudioLines size={17} /><div><strong>Spoken answer</strong><audio ref={audioRef} controls preload="auto" src={answerAudioUrl}>Your browser does not support audio playback.</audio></div></div>}
          </section>
          <aside className="qa-side-rail">
            <DocumentPicker
              documents={documents}
              selectedIds={selectedIds}
              ranges={ranges}
              loading={documentsLoading}
              disabled={busy}
              open={documentsOpen}
              onOpenChange={setDocumentsOpen}
              onToggle={toggleDocument}
              onRange={updateRange}
            />
            <div className="qa-language-card">
              <span>RESPONSE SETTINGS</span>
              <label>Answer language
                <select value={responseLanguage} onChange={(event) => setResponseLanguage(event.target.value)} disabled={busy}>
                  {responseLanguages.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
                </select>
              </label>
              <p>The response language is independent of the newspaper’s source language.</p>
            </div>
            <div className="qa-side-note"><ShieldCheck size={16} /><span>Only the selected newspapers and page ranges are searched. No live web results are mixed into your answer.</span></div>
          </aside>
        </div>
      )}

      {isVoice && messages.length > 0 && (
        <motion.section className="voice-chat-history" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
          <div className="voice-chat-history-head"><div><span>YOUR CONVERSATION</span><h2>What we’ve discussed</h2></div><button onClick={startNewChat}>Clear conversation <X size={14} /></button></div>
          <div className="voice-chat-history-list">
            {messages.map((message, index) => <ChatMessageBubble key={index} message={message} onRead={(text, language) => void speakAnswer(text, language, true)} busy={busy} />)}
          </div>
          {answerAudioUrl && <div className="voice-answer-player"><AudioLines size={18} /><div><strong>Spoken answer</strong><audio ref={audioRef} controls preload="auto" src={answerAudioUrl}>Your browser does not support audio playback.</audio></div></div>}
        </motion.section>
      )}

      {!selectedCount && !documentsLoading && (
        <motion.div className="chat-no-documents" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
          <FileText size={20} /><div><strong>No completed newspaper yet</strong><p>Scan a newspaper or upload a PDF first. Once OCR is complete, it will appear here automatically.</p></div><Link href="/scan">Upload a newspaper <ArrowUp size={14} /></Link>
        </motion.div>
      )}
    </div>
  );
}

function DocumentPicker({
  documents, selectedIds, ranges, loading, disabled, open, onOpenChange, onToggle, onRange,
}: {
  documents: DocumentRecord[];
  selectedIds: string[];
  ranges: Record<string, PageRange>;
  loading: boolean;
  disabled: boolean;
  open: boolean;
  onOpenChange: (value: boolean) => void;
  onToggle: (id: string, checked: boolean) => void;
  onRange: (id: string, edge: "first" | "last", value: number) => void;
}) {
  return (
    <section className="chat-source-panel">
      <button className="chat-source-panel-head" onClick={() => onOpenChange(!open)} aria-expanded={open}>
        <span><FileText size={16} /> YOUR NEWSPAPERS</span><span>{selectedIds.length}/5 <span className={"chat-source-chevron " + (open ? "is-open" : "")}>⌄</span></span>
      </button>
      <AnimatePresence initial={false}>
        {open && <motion.div className="chat-source-panel-body" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}>
          {loading ? <div className="chat-source-empty"><LoaderCircle size={16} className="voice-orb-spin" /> Loading your library…</div>
            : documents.length ? documents.map((document) => {
              const selected = selectedIds.includes(document.id);
              const pageCount = document.page_count ?? 1;
              const range = ranges[document.id] ?? { first: 1, last: pageCount };
              return <div className={"chat-source-item " + (selected ? "is-selected" : "")} key={document.id}>
                <label className="chat-source-check">
                  <input type="checkbox" checked={selected} disabled={disabled || (!selected && selectedIds.length >= 5)} onChange={(event) => onToggle(document.id, event.target.checked)} />
                  <span className="chat-source-icon"><FileText size={15} /></span>
                  <span className="chat-source-meta"><strong>{document.original_filename}</strong><small>{document.content_type === "application/pdf" ? pageCount + (pageCount === 1 ? " page PDF" : " pages PDF") : "Image · Page 1"}</small></span>
                </label>
                {selected && <div className="chat-source-range">
                  <label>From <input type="number" min={1} max={pageCount} value={range.first} disabled={disabled} onChange={(event) => onRange(document.id, "first", Number(event.target.value))} /></label>
                  <label>To <input type="number" min={1} max={pageCount} value={range.last} disabled={disabled} onChange={(event) => onRange(document.id, "last", Number(event.target.value))} /></label>
                </div>}
              </div>;
            }) : <div className="chat-source-empty">Your completed uploads will appear here.</div>}
          {documents.length > 0 && <p className="chat-source-help">Choose up to five documents. Answers use only the selected page ranges.</p>}
        </motion.div>}
      </AnimatePresence>
    </section>
  );
}

function ChatMessageBubble({
  message, onRead, busy,
}: {
  message: ChatMessage;
  onRead: (text: string, language: string) => void;
  busy: boolean;
}) {
  const cited = new Set(Array.from(message.content.matchAll(/\[S(\d+)\]/g), (match) => Number(match[1])));
  const sources = message.sources?.filter((source) => cited.has(source.reference_id)) ?? [];
  const language = message.responseLanguage ?? "en-IN";
  return (
    <motion.article
      className={"qa-message " + (message.role === "user" ? "qa-message--user" : "qa-message--assistant")}
      initial={{ opacity: 0, y: 12, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -6 }}
      transition={{ duration: 0.28 }}
    >
      <div className="qa-message-avatar">{message.role === "user" ? "YOU" : <AudioLines size={17} />}</div>
      <div className="qa-message-body">
        <div className="qa-message-heading"><strong>{message.role === "user" ? "You" : "Bharat Voice"}</strong><span>{message.role === "user" ? "QUESTION" : "ANSWER"}</span></div>
        <p>{message.content}</p>
        {message.languageNote && <small className="qa-message-language">{message.languageNote}</small>}
        {message.role === "assistant" && message.claimsVerified && <div className="qa-grounded-pill"><CheckCircle2 size={13} /> Cited claims checked against selected pages</div>}
        {sources.length > 0 && <div className="qa-citation-grid">{sources.map((source) => (
          <div className="qa-citation" key={source.reference_id}>
            <span>[S{source.reference_id}]</span>
            <div><strong>{source.document_name || "Newspaper"}{source.page_number ? " · Page " + source.page_number : ""}</strong><p>{source.excerpt}</p></div>
          </div>
        ))}</div>}
        {message.role === "assistant" && <button className="qa-read-answer" onClick={() => onRead(message.content, language)} disabled={busy}><Volume2 size={14} /> Read answer aloud</button>}
      </div>
    </motion.article>
  );
}
