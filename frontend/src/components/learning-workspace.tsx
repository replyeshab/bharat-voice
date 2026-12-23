"use client";

import Link from "next/link";
import { ArrowRight, BookOpenText, FileText, Languages, MessageCircleQuestion, Mic, Pause, Play, PlayCircle, Sparkles, Volume2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, apiBlob, ApiError, type DocumentRecord } from "@/lib/api";
import { MathExpression } from "@/components/math-expression";
import { ConceptMapView, type ConceptMapData } from "@/components/concept-map";

type ChatSource = {
  reference_id: number;
  evidence_type?: "text" | "visual" | "web";
  document_id: string | null;
  document_name: string | null;
  page_number: number | null;
  excerpt: string;
  title?: string | null;
  url?: string | null;
};

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
};

type ChatResult = {
  answer: string;
  sources: ChatSource[];
  model: string;
  grounded: boolean;
  claims_verified: boolean;
  response_language: string;
};

type SummaryStyle = "quick" | "detailed" | "exam";

type FormulaCandidate = {
  page: number | null;
  region_id: string | null;
  ocr_text: string;
  paddle_ocr_formula_text?: string | null;
  pix2text_latex_candidate?: string | null;
  vision_latex_candidate?: string | null;
  independent_candidates_agree: boolean | null;
  review_status: "unverified" | string;
  detection_source?: string | null;
};

type VisualObservation = {
  page: number | null;
  region_id: string | null;
  detected_kind: "figure" | "table" | string;
  detection_source?: string | null;
  structural_description?: string | null;
  labels?: unknown;
  relationships?: unknown;
  transcription?: string | null;
  latex_candidate?: string | null;
  ocr_text?: string;
  ocr_confidence?: number | null;
  needs_human_review?: boolean;
  candidate_type?: string | null;
  uncertainties?: unknown;
  review_status: "unverified" | string;
};

type NewspaperBlock = {
  page: number;
  block_id?: string | null;
  text: string;
  layout_tag?: string | null;
  classification?: {
    kind: string;
    confidence: number;
    reasons: string[];
    include_in_news: boolean;
    needs_review: boolean;
  };
};

type SummaryResult = {
  newspaper_warning?: string | null;
  newspaper_classification?: {
    news_candidates?: number;
    advertisements?: number;
    classifieds?: number;
    advertisement_candidates?: number;
    needs_review?: number;
  };
  newspaper_content?: {
    news_blocks?: NewspaperBlock[];
    articles?: Array<{ article_id: string; page: number; headline: string | null; text: string; confidence: number }>;
    advertisements?: NewspaperBlock[];
    classifieds?: NewspaperBlock[];
    advertisement_candidates?: NewspaperBlock[];
    review_blocks?: NewspaperBlock[];
  };
  summary: string;
  concept_map?: ConceptMapData | null;
  concept_map_warning?: string | null;
  summary_style: SummaryStyle;
  response_language: string;
  requested_response_language?: string;
  translation_applied?: boolean;
  summary_mode?: string;
  conceptual_explanation?: string;
  source_conceptual_explanation?: string;
  conceptual_sources?: Array<{
    reference_id: number;
    document_id: string;
    document_name: string;
    page_number: number | null;
    excerpt: string;
  }>;
  conceptual_claims_verified?: boolean;
  conceptual_review_warning?: string | null;
  source_language?: string;
  visual_model_status?: string;
  math_model_status?: string;
  handwriting_model_status?: string;
  native_tables?: Array<{
    page: number;
    table_id: string;
    bbox: number[];
    rows: string[][];
    columns: number;
    status: string;
    needs_human_review: boolean;
    note: string;
  }>;
  local_ocr_review_regions?: number;
  document_name: string;
  characters_processed: number;
  visual_regions_analyzed?: number;
  visual_regions_needing_review?: number;
  visual_regions_failed?: number;
  visual_layout_pages_analyzed?: number;
  visual_regions_sent_to_vision?: number;
  local_layout_enabled?: boolean;
  formula_candidates?: FormulaCandidate[];
  visual_observations?: VisualObservation[];
  visual_analysis_warning?: string | null;
};

type DocumentDetail = {
  id: string;
  filename: string;
  status: string;
  ocr_provider?: string;
  ocr_text: string | null;
  source_language: string;
  detected_language: string | null;
};

type DubbingProject = {
  id: string;
  original_filename: string;
  source_language: string;
  target_language: string;
  status: "queued" | "uploading" | "processing" | "completed" | "failed" | string;
  progress: number;
  current_step: string | null;
  error_message: string | null;
  download_url: string | null;
  preview_url: string | null;
  subtitle_url: string | null;
};

type VideoTranscriptSessionSummary = {
  id: string;
  source_title: string;
  source_language: string;
  target_language: string;
  status: "active" | "completed" | "interrupted" | "failed" | string;
  visual_consent?: boolean;
  started_at: string;
  ended_at: string | null;
  segment_count: number;
};

type VideoTranscriptSegment = {
  id: string;
  sequence_index: number;
  source_language: string;
  target_language: string;
  source_text: string;
  translated_text: string | null;
  audio_start_s: number | null;
  audio_end_s: number | null;
  audio_start: string | null;
  audio_end: string | null;
  video_start_s?: number | null;
  video_end_s?: number | null;
  video_start?: string | null;
  video_end?: string | null;
  video_time_mapping?: string | null;
};

type VideoTranscriptDetail = VideoTranscriptSessionSummary & {
  segments: VideoTranscriptSegment[];
  timestamp_note: string;
  limit: number;
  offset: number;
};

type VideoSummaryResult = {
  session_id: string;
  concept_map?: ConceptMapData | null;
  concept_map_warning?: string | null;
  source_title: string;
  summary: string;
  summary_style: SummaryStyle;
  response_language: string;
  segments_processed: number;
  characters_processed: number;
  reference_timestamps: Array<{
    reference: number;
    segment_id: string;
    audio_start: string;
    audio_end: string;
    video_start?: string | null;
    video_end?: string | null;
    video_time_mapping?: string | null;
  }>;
  timestamp_note: string;
};

type VideoChatSource = {
  reference_id: number;
  segment_id: string | null;
  audio_start_s: number | null;
  audio_end_s: number | null;
  audio_start: string | null;
  audio_end: string | null;
  video_start_s?: number | null;
  video_end_s?: number | null;
  video_start?: string | null;
  video_end?: string | null;
  video_time_mapping?: string | null;
  excerpt: string;
};

type VideoChatResult = {
  answer: string;
  sources: VideoChatSource[];
  grounded: boolean;
  claims_verified: boolean;
  response_language: string;
  model: string;
  timestamp_note?: string;
};

type VideoChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: VideoChatSource[];
};

const dubbingLanguages = [
  { code: "en", label: "English" },
  { code: "as", label: "Assamese" },
  { code: "bn", label: "Bengali" },
  { code: "gu", label: "Gujarati" },
  { code: "hi", label: "Hindi" },
  { code: "kn", label: "Kannada" },
  { code: "ml", label: "Malayalam" },
  { code: "mr", label: "Marathi" },
  { code: "or", label: "Odia" },
  { code: "pa", label: "Punjabi" },
  { code: "ta", label: "Tamil" },
  { code: "te", label: "Telugu" },
];

const languages = [
  { code: "en", label: "English" },
  { code: "as", label: "অসমীয়া · Assamese" },
  { code: "bn", label: "বাংলা · Bengali" },
  { code: "brx", label: "बड़ो · Bodo" },
  { code: "doi", label: "डोगरी · Dogri" },
  { code: "gu", label: "ગુજરાતી · Gujarati" },
  { code: "hi", label: "हिन्दी · Hindi" },
  { code: "ks", label: "کٲشُر · Kashmiri" },
  { code: "kok", label: "कोंकणी · Konkani" },
  { code: "mai", label: "मैथिली · Maithili" },
  { code: "ml", label: "മലയാളം · Malayalam" },
  { code: "mni", label: "মৈতৈলোন্ · Manipuri" },
  { code: "mr", label: "मराठी · Marathi" },
  { code: "ne", label: "नेपाली · Nepali" },
  { code: "or", label: "ଓଡ଼ିଆ · Odia" },
  { code: "pa", label: "ਪੰਜਾਬੀ · Punjabi" },
  { code: "sa", label: "संस्कृतम् · Sanskrit" },
  { code: "sat", label: "ᱥᱟᱱᱛᱟᱲᱤ · Santali" },
  { code: "sd", label: "سنڌي · Sindhi" },
  { code: "ta", label: "தமிழ் · Tamil" },
  { code: "te", label: "తెలుగు · Telugu" },
  { code: "ur", label: "اردو · Urdu" },
];

const suggestedQuestions = [
  "Give me the main stories in this newspaper.",
  "Explain the most important story in simple language.",
  "What are the key facts and people mentioned?",
];

const followUps = [
  "Explain this news story in simpler language.",
  "What background context helps explain this story?",
  "What are the key events and their implications?",
];

function renderInlineMarkdown(value: string, keyPrefix: string): ReactNode[] {
  const tokens = value
    .split(/(\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\*\*[^*]+\*\*|`[^`]+`)/g)
    .filter(Boolean);
  return tokens.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={keyPrefix + "-b-" + index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={keyPrefix + "-c-" + index} className="rounded bg-slate-100 px-1 py-0.5 text-[0.92em]">{part.slice(1, -1)}</code>;
    }
    if (part.startsWith("$") && part.endsWith("$")) {
      return <MathExpression key={keyPrefix + "-math-" + index} latex={part.slice(2, -2)} displayMode className="my-2 max-w-full" />;
    }
    if (part.startsWith("$") && part.endsWith("$")) {
      return <MathExpression key={keyPrefix + "-math-" + index} latex={part.slice(1, -1)} />;
    }
    if (part.startsWith("\\[") && part.endsWith("\\]")) {
      return <MathExpression key={keyPrefix + "-math-" + index} latex={part.slice(2, -2)} displayMode className="my-2 max-w-full" />;
    }
    if (part.startsWith("\\(") && part.endsWith("\\)")) {
      return <MathExpression key={keyPrefix + "-math-" + index} latex={part.slice(2, -2)} />;
    }
    return <span key={keyPrefix + "-t-" + index}>{part}</span>;
  });
}

function parseMarkdownTableRow(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isMarkdownTableSeparator(line: string): boolean {
  const cells = parseMarkdownTableRow(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function renderStudyNotes(markdown: string): ReactNode[] {
  const lines = markdown.split("\n");
  const rendered: ReactNode[] = [];
  let index = 0;

  while (index < lines.length) {
    const raw = lines[index];
    const line = raw.trim();
    if (!line) {
      index += 1;
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && isMarkdownTableSeparator(lines[index + 1].trim())) {
      const headers = parseMarkdownTableRow(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && lines[index].trim().includes("|")) {
        rows.push(parseMarkdownTableRow(lines[index]));
        index += 1;
      }
      rendered.push(
        <div key={"table-" + index} className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full min-w-[420px] border-collapse text-left text-xs">
            <thead className="bg-slate-100">
              <tr>{headers.map((cell, cellIndex) => <th key={cellIndex} className="border-b border-slate-200 px-3 py-2 font-semibold text-slate-800">{renderInlineMarkdown(cell, "th-" + index + "-" + cellIndex)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={rowIndex} className="odd:bg-white even:bg-slate-50">
                  {headers.map((_, cellIndex) => <td key={cellIndex} className="border-b border-slate-100 px-3 py-2 align-top leading-5 text-slate-700">{renderInlineMarkdown(row[cellIndex] ?? "", "td-" + index + "-" + rowIndex + "-" + cellIndex)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      const content = renderInlineMarkdown(heading[2], "h-" + index);
      if (level <= 2) rendered.push(<h3 key={"h-" + index} className="pt-3 text-base font-semibold text-slate-900">{content}</h3>);
      else rendered.push(<h4 key={"h-" + index} className="pt-2 text-sm font-semibold text-slate-800">{content}</h4>);
      index += 1;
      continue;
    }

    const bullet = line.match(/^[-*]\s+(.+)$/);
    const ordered = line.match(/^\d+[.)]\s+(.+)$/);
    if (bullet || ordered) {
      const orderedList = Boolean(ordered);
      const items: string[] = [];
      while (index < lines.length) {
        const current = lines[index].trim();
        const match = orderedList
          ? current.match(/^\d+[.)]\s+(.+)$/)
          : current.match(/^[-*]\s+(.+)$/);
        if (!match) break;
        items.push(match[1]);
        index += 1;
      }
      const children = items.map((item, itemIndex) => (
        <li key={"li-" + index + "-" + itemIndex} className="leading-7">{renderInlineMarkdown(item, "li-" + index + "-" + itemIndex)}</li>
      ));
      rendered.push(orderedList
        ? <ol key={"ol-" + index} className="list-decimal space-y-1 pl-6 text-sm text-slate-800">{children}</ol>
        : <ul key={"ul-" + index} className="list-disc space-y-1 pl-6 text-sm text-slate-800">{children}</ul>);
      continue;
    }

    const paragraph: string[] = [line];
    index += 1;
    while (index < lines.length && lines[index].trim() && !/^(#{1,4})\s+/.test(lines[index].trim()) && !/^[-*]\s+/.test(lines[index].trim()) && !/^\d+[.)]\s+/.test(lines[index].trim())) {
      paragraph.push(lines[index].trim());
      index += 1;
    }
    rendered.push(<p key={"p-" + index} className="text-sm leading-7 text-slate-800">{renderInlineMarkdown(paragraph.join(" "), "p-" + index)}</p>);
  }

  return rendered;
}


function ReadAloudButton({ text, language }: { text: string; language: string }) {
  const [busy, setBusy] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlRef = useRef<string | null>(null);

  useEffect(() => () => {
    audioRef.current?.pause();
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
  }, []);

  async function togglePlayback() {
    if (audioRef.current && !audioRef.current.paused) {
      audioRef.current.pause();
      setPlaying(false);
      return;
    }
    if (audioRef.current && audioRef.current.paused) {
      if (audioRef.current.ended) audioRef.current.currentTime = 0;
      await audioRef.current.play();
      setPlaying(true);
      return;
    }
    if (!text.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const blob = await apiBlob("/ai/text-to-speech", {
        method: "POST",
        body: JSON.stringify({ text: text.slice(0, 30000), language: language || "en" }),
      });
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => setPlaying(false);
      audio.onerror = () => { setPlaying(false); setError("Audio playback failed."); };
      await audio.play();
      setPlaying(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Speech is unavailable right now.");
    } finally {
      setBusy(false);
    }
  }

  return <span className="inline-flex flex-col items-start gap-1">
    <button type="button" onClick={() => void togglePlayback()} disabled={busy || !text.trim()} className="inline-flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-50" aria-label={playing ? "Pause narration" : "Listen to this text"}>
      {busy ? <Volume2 size={14} className="animate-pulse" /> : playing ? <Pause size={14} /> : <Play size={14} />}
      {busy ? "Preparing audio…" : playing ? "Pause audio" : "Listen"}
    </button>
    {error && <span role="status" className="text-[11px] text-rose-700">{error}</span>}
  </span>;
}

function VoiceQuestionButton({ language, onTranscript }: { language: string; onTranscript: (text: string) => void }) {
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => () => {
    recorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function toggleRecording() {
    setError("");
    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser does not support microphone recording.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => { if (event.data.size) chunksRef.current.push(event.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        setBusy(true);
        try {
          const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
          const form = new FormData();
          form.append("file", blob, "bharatvoice-question.webm");
          form.append("language_code", language || "unknown");
          form.append("mode", "transcribe");
          const result = await api<{ transcript?: string; text?: string }>("/ai/speech-to-text", { method: "POST", body: form });
          const transcript = (result.transcript || result.text || "").trim();
          if (!transcript) throw new Error("No speech was detected. Please try again.");
          onTranscript(transcript);
        } catch (caught) {
          setError(caught instanceof Error ? caught.message : "Voice transcription failed.");
        } finally {
          setBusy(false);
        }
      };
      recorder.start();
      setRecording(true);
    } catch {
      setError("Microphone access was denied or is unavailable.");
    }
  }

  return <span className="inline-flex flex-col items-start gap-1">
    <button type="button" onClick={() => void toggleRecording()} disabled={busy} className={`inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-semibold ${recording ? "border-rose-300 bg-rose-100 text-rose-800" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"} disabled:opacity-50`} aria-pressed={recording}>
      <Mic size={14} /> {busy ? "Transcribing…" : recording ? "Stop recording" : "Ask by voice"}
    </button>
    {error && <span role="status" className="text-[11px] text-rose-700">{error}</span>}
  </span>;
}

export type LearningSection = "summaries" | "ask" | "translate" | "video";

export function LearningWorkspace({ initialDocumentId, initialSection = "summaries" }: { initialDocumentId?: string; initialSection?: LearningSection }) {
  const requestedDocumentId = initialDocumentId ?? null;
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [retryingDocumentId, setRetryingDocumentId] = useState<string | null>(null);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoSourceLanguage, setVideoSourceLanguage] = useState("en");
  const [videoTargetLanguage, setVideoTargetLanguage] = useState("bn");
  const [dubbingConsent, setDubbingConsent] = useState(false);
  const [dubbingBusy, setDubbingBusy] = useState(false);
  const [videoProject, setVideoProject] = useState<DubbingProject | null>(null);
  const [videoSessions, setVideoSessions] = useState<VideoTranscriptSessionSummary[]>([]);
  const [videoSessionsLoading, setVideoSessionsLoading] = useState(false);
  const [selectedVideoSessionId, setSelectedVideoSessionId] = useState<string | null>(null);
  const [selectedVideoSession, setSelectedVideoSession] = useState<VideoTranscriptDetail | null>(null);
  const [videoSessionLoading, setVideoSessionLoading] = useState(false);
  const [videoSummary, setVideoSummary] = useState<VideoSummaryResult | null>(null);
  const [videoSummaryBusy, setVideoSummaryBusy] = useState<SummaryStyle | null>(null);
  const [videoQuestion, setVideoQuestion] = useState("");
  const [videoChatMessages, setVideoChatMessages] = useState<VideoChatMessage[]>([]);
  const [videoChatBusy, setVideoChatBusy] = useState(false);
  const [responseLanguage, setResponseLanguage] = useState("bn");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [summaryBusy, setSummaryBusy] = useState<SummaryStyle | null>(null);
  const [sourceLanguageOverride, setSourceLanguageOverride] = useState("");
  const [mathSpeechBusy, setMathSpeechBusy] = useState<string | null>(null);
  const mathAudioRef = useRef<HTMLAudioElement | null>(null);
  const mathAudioUrlRef = useRef<string | null>(null);
  const autoSummaryStartedFor = useRef<string | null>(null);
  const [translatedDocument, setTranslatedDocument] = useState<string | null>(null);
  const [translationBusy, setTranslationBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedDocuments = useMemo(
    () => documents.filter((document) => selectedIds.includes(document.id)),
    [documents, selectedIds],
  );
  const primarySummaryDocument = selectedDocuments[0] ?? null;
  const sourceLanguageNeedsConfirmation = Boolean(
    primarySummaryDocument
    && !primarySummaryDocument.detected_language
    && ["", "auto", "unknown"].includes((primarySummaryDocument.source_language || "").toLowerCase()),
  );
  const readyDocuments = useMemo(
    () => documents.filter((document) => document.status === "completed"),
    [documents],
  );
  const pendingDocuments = useMemo(
    () => documents.filter((document) => document.status === "queued" || document.status === "processing"),
    [documents],
  );
  const failedDocuments = useMemo(
    () => documents.filter((document) => document.status === "failed"),
    [documents],
  );
  const hasPendingDocuments = pendingDocuments.length > 0;

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    try {
      const rows = await api<DocumentRecord[]>("/documents?limit=100");
      const ready = rows.filter((item) => item.status === "completed");
      setDocuments(rows);
      setSelectedIds((current) => {
        const stillAvailable = current.filter((id) => ready.some((item) => item.id === id));
        return stillAvailable.length ? stillAvailable : ready[0] ? [ready[0].id] : [];
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load your newspaper library.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  useEffect(() => () => {
    mathAudioRef.current?.pause();
    if (mathAudioUrlRef.current) URL.revokeObjectURL(mathAudioUrlRef.current);
    mathAudioRef.current = null;
    mathAudioUrlRef.current = null;
  }, []);

  useEffect(() => {
    if (!hasPendingDocuments) return;
    let active = true;
    let polling = false;
    const refreshProcessingDocuments = async () => {
      if (polling) return;
      polling = true;
      try {
        const latest = await api<DocumentRecord[]>("/documents?limit=100");
        if (active) setDocuments(latest);
      } catch {
        // Keep the visible processing state and retry on the next interval.
      } finally {
        polling = false;
      }
    };
    const timer = window.setInterval(() => void refreshProcessingDocuments(), 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [hasPendingDocuments]);

  async function retryDocumentOcr(documentId: string) {
    const document = documents.find((item) => item.id === documentId);
    if (!document) return;
    if (!window.confirm("Retry OCR for this document? The selected provider may consume additional API credits.")) return;
    setRetryingDocumentId(documentId);
    setError("");
    try {
      const form = new FormData();
      form.append("paid_ocr_consent", "true");
      const updated = await api<DocumentRecord>("/documents/" + documentId + "/retry", {
        method: "POST",
        body: form,
      });
      setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice("OCR retry queued. The document will become available when processing finishes.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not retry document extraction.");
    } finally {
      setRetryingDocumentId(null);
    }
  }

  useEffect(() => {
    if (loading || !requestedDocumentId) return;
    const requestedDocument = documents.find((document) => document.id === requestedDocumentId);
    if (!requestedDocument || requestedDocument.status !== "completed") return;
    setSelectedIds((current) => (
      current.length === 1 && current[0] === requestedDocumentId
        ? current
        : [requestedDocumentId]
    ));
  }, [documents, loading, requestedDocumentId]);

  useEffect(() => {
    if (videoTargetLanguage !== videoSourceLanguage) return;
    const alternative = dubbingLanguages.find((language) => language.code !== videoSourceLanguage);
    if (alternative) setVideoTargetLanguage(alternative.code);
  }, [videoSourceLanguage, videoTargetLanguage]);

  useEffect(() => {
    if (initialSection !== "video") return;
    let active = true;
    let polling = false;
    const refreshSessions = async () => {
      if (polling) return;
      polling = true;
      try {
        const result = await api<{ items: VideoTranscriptSessionSummary[] }>("/video-sessions?limit=50");
        if (!active) return;
        setVideoSessions(result.items);
        setSelectedVideoSessionId((current) => {
          if (current && result.items.some((item) => item.id === current)) return current;
          return result.items[0]?.id ?? null;
        });
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Could not load saved video transcripts.");
      } finally {
        polling = false;
      }
    };
    setVideoSessionsLoading(true);
    void refreshSessions().finally(() => {
      if (active) setVideoSessionsLoading(false);
    });
    const timer = window.setInterval(() => void refreshSessions(), 10000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [initialSection]);

  useEffect(() => {
    if (!selectedVideoSessionId || initialSection !== "video") {
      setSelectedVideoSession(null);
      setVideoSummary(null);
      return;
    }
    let active = true;
    let polling = false;
    const refreshDetail = async () => {
      if (polling) return;
      polling = true;
      try {
        const detail = await api<VideoTranscriptDetail>("/video-sessions/" + selectedVideoSessionId + "?limit=1000");
        if (active) setSelectedVideoSession(detail);
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Could not load the selected transcript.");
      } finally {
        polling = false;
      }
    };
    setVideoSessionLoading(true);
    void refreshDetail().finally(() => {
      if (active) setVideoSessionLoading(false);
    });
    const timer = window.setInterval(() => {
      if (selectedVideoSession?.status === "active") void refreshDetail();
    }, 8000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [initialSection, selectedVideoSessionId, selectedVideoSession?.status]);

  useEffect(() => {
    if (!videoProject || !["queued", "uploading", "processing"].includes(videoProject.status)) return;
    let active = true;
    let polling = false;
    const refreshStatus = async () => {
      if (polling) return;
      polling = true;
      try {
        const latest = await api<DubbingProject>("/ai/video-dubbing/" + videoProject.id);
        if (active) setVideoProject(latest);
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Could not refresh video dubbing status.");
      } finally {
        polling = false;
      }
    };
    void refreshStatus();
    const timer = window.setInterval(() => void refreshStatus(), 8000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [videoProject?.id, videoProject?.status]);

  function toggleDocument(id: string, checked: boolean) {
    if (initialSection !== "ask") {
      setError("");
      setNotice("");
      setSummary(null);
      setTranslatedDocument(null);
      setMessages([]);
      setSelectedIds(checked ? [id] : []);
      return;
    }
    if (checked && !selectedIds.includes(id) && selectedIds.length >= 5) {
      setError("Choose up to five newspapers in one conversation.");
      return;
    }
    setError("");
    setNotice("");
    setSummary(null);
    setTranslatedDocument(null);
    setMessages([]);
    setSourceLanguageOverride("");
    setSelectedIds((current) => checked
      ? current.includes(id) ? current : [...current, id]
      : current.filter((value) => value !== id));
  }

  async function generateSummary(style: SummaryStyle, documentIdOverride?: string) {
    const documentId = documentIdOverride ?? selectedIds[0];
    if (!documentId) {
      setError("Select one processed newspaper PDF before generating a summary.");
      return;
    }
    setSummaryBusy(style);
    setError("");
    setNotice("");
    setSummary(null);
    try {
      const result = await api<SummaryResult>("/ai/education-summary", {
        method: "POST",
        body: JSON.stringify({
          document_id: documentId,
          summary_style: style,
          response_language: responseLanguage,
          source_language: sourceLanguageOverride || null,
        }),
      });
      setSummary(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not generate the newspaper summary.");
    } finally {
      setSummaryBusy(null);
    }
  }

  useEffect(() => {
    if (
      loading
      || initialSection !== "summaries"
      || !requestedDocumentId
      || autoSummaryStartedFor.current === requestedDocumentId
    ) return;
    const requestedDocument = documents.find((document) => document.id === requestedDocumentId);
    if (!requestedDocument || requestedDocument.status !== "completed") return;

    // Mark before starting the request so React Strict Mode and polling cannot duplicate it.
    autoSummaryStartedFor.current = requestedDocumentId;
    void generateSummary("quick", requestedDocumentId);
  }, [documents, initialSection, loading, requestedDocumentId]);

  async function speakMath(latex: string, candidateId: string) {
    if (!latex.trim() || mathSpeechBusy) return;
    setMathSpeechBusy(candidateId);
    setError("");
    try {
      const audioBlob = await apiBlob("/ai/math-to-speech", {
        method: "POST",
        body: JSON.stringify({ latex, language: responseLanguage }),
      });
      mathAudioRef.current?.pause();
      if (mathAudioUrlRef.current) URL.revokeObjectURL(mathAudioUrlRef.current);
      const objectUrl = URL.createObjectURL(audioBlob);
      const audio = new Audio(objectUrl);
      mathAudioRef.current = audio;
      mathAudioUrlRef.current = objectUrl;
      audio.onended = () => {
        URL.revokeObjectURL(objectUrl);
        if (mathAudioUrlRef.current === objectUrl) mathAudioUrlRef.current = null;
        if (mathAudioRef.current === audio) mathAudioRef.current = null;
      };
      audio.onerror = () => {
        URL.revokeObjectURL(objectUrl);
        if (mathAudioUrlRef.current === objectUrl) mathAudioUrlRef.current = null;
        if (mathAudioRef.current === audio) mathAudioRef.current = null;
        setError("The generated formula audio could not be played.");
      };
      await audio.play();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not read this formula aloud.");
    } finally {
      setMathSpeechBusy(null);
    }
  }

  async function generateVideoSummary(style: SummaryStyle) {
    if (!selectedVideoSessionId) return;
    setVideoSummaryBusy(style);
    setVideoSummary(null);
    setError("");
    setNotice("");
    try {
      const result = await api<VideoSummaryResult>("/video-sessions/" + selectedVideoSessionId + "/summary", {
        method: "POST",
        body: JSON.stringify({
          summary_style: style,
          response_language: responseLanguage,
        }),
      });
      setVideoSummary(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not summarize this video transcript.");
    } finally {
      setVideoSummaryBusy(null);
    }
  }

  async function askVideoQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const prompt = videoQuestion.trim();
    if (!prompt || !selectedVideoSessionId || videoChatBusy) return;
    setVideoChatBusy(true);
    setError("");
    try {
      const result = await api<VideoChatResult>("/video-sessions/" + selectedVideoSessionId + "/chat", {
        method: "POST",
        body: JSON.stringify({
          question: prompt,
          response_language: responseLanguage,
          history: videoChatMessages.slice(-6).map(({ role, content }) => ({ role, content })),
        }),
      });
      setVideoChatMessages((current) => [
        ...current,
        { role: "user", content: prompt },
        { role: "assistant", content: result.answer, sources: result.sources },
      ]);
      setVideoQuestion("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not answer from this video transcript.");
    } finally {
      setVideoChatBusy(false);
    }
  }

  async function deleteVideoTranscript(sessionId: string) {
    if (!window.confirm("Delete this saved video transcript and its generated transcript data?")) return;
    try {
      await api<void>("/video-sessions/" + sessionId, { method: "DELETE" });
      const remaining = videoSessions.filter((item) => item.id !== sessionId);
      setVideoSessions(remaining);
      setSelectedVideoSessionId(remaining[0]?.id ?? null);
      setSelectedVideoSession(null);
      setVideoSummary(null);
      setVideoChatMessages([]);
      setVideoQuestion("");
      setNotice("Video transcript deleted.");
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete this video transcript.");
    }
  }

  async function submitVideoDubbing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!videoFile) {
      setError("Choose an educational video first.");
      return;
    }
    if (!dubbingConsent) {
      setError("Confirm that third-party dubbing charges may apply.");
      return;
    }
    setDubbingBusy(true);
    setError("");
    setNotice("");
    setVideoProject(null);
    try {
      const form = new FormData();
      form.append("file", videoFile);
      form.append("source_language", videoSourceLanguage);
      form.append("target_language", videoTargetLanguage);
      form.append("cost_consent", "true");
      const result = await api<DubbingProject>("/ai/video-dubbing", {
        method: "POST",
        body: form,
      });
      setVideoProject(result);
      setVideoFile(null);
      setDubbingConsent(false);
      setNotice("Your video has been queued for dubbing. You can leave this page and return to check its status.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The video could not be submitted for dubbing.");
    } finally {
      setDubbingBusy(false);
    }
  }

  async function translateSelectedDocument() {
    const documentId = selectedIds[0];
    if (!documentId) {
      setError("Select one processed newspaper before translating.");
      return;
    }
    setTranslationBusy(true);
    setError("");
    setNotice("");
    setTranslatedDocument(null);
    try {
      const document = await api<DocumentDetail>("/documents/" + documentId);
      if (!document.ocr_text?.trim()) {
        throw new Error("The selected newspaper does not contain readable extracted text.");
      }
      const separated = await api<{
        editorial_text: string;
        counts: Record<string, number>;
        classification_status: string;
      }>("/documents/" + documentId + "/newspaper-content");
      if (!separated.editorial_text?.trim()) {
        throw new Error("No article text could be separated confidently. Check the original pages or reprocess the PDF before translating.");
      }
      let source = (sourceLanguageOverride || document.detected_language || document.source_language || "").toLowerCase().split("-", 1)[0];
      if (!source || ["auto", "unknown"].includes(source)) {
        const detected = await api<{ detected: boolean; language: string | null; needs_review: boolean }>("/ai/detect-language", {
          method: "POST",
          body: JSON.stringify({ text: separated.editorial_text.slice(0, 12000) }),
        });
        if (!detected.detected || !detected.language || detected.needs_review) {
          throw new Error("The article language is ambiguous. Confirm the newspaper's source language before translating.");
        }
        source = detected.language;
      }
      if (source === responseLanguage) {
        throw new Error("The newspaper is already in the selected output language. Choose a different language.");
      }
      const result = await api<{ translated_text: string }>("/ai/translate", {
        method: "POST",
        body: JSON.stringify({
          text: separated.editorial_text,
          source_language: source,
          target_language: responseLanguage,
          document_id: documentId,
        }),
      });
      setTranslatedDocument(result.translated_text);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The document could not be translated.");
    } finally {
      setTranslationBusy(false);
    }
  }

  async function askQuestion(rawQuestion: string) {
    const prompt = rawQuestion.trim();
    if (!prompt || !selectedIds.length || chatBusy) return;
    setChatBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api<ChatResult>("/ai/learning-chat", {
        method: "POST",
        body: JSON.stringify({
            document_ids: selectedIds,
          question: prompt,
          response_language: responseLanguage,
          history: messages.slice(-6).map(({ role, content }) => ({ role, content })),
        }),
      });
      setMessages((current) => [
        ...current,
        { role: "user", content: prompt },
        { role: "assistant", content: result.answer, sources: result.sources },
      ]);
      setQuestion("");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        setError("Wait for document processing to finish before asking questions.");
      } else if (caught instanceof ApiError && caught.status === 503) {
        setError("The newspaper assistant needs its language-model service configured on the backend.");
      } else {
        setError(caught instanceof Error ? caught.message : "BharatVoice could not answer from the selected newspaper.");
      }
    } finally {
      setChatBusy(false);
    }
  }

  const styleLabel = (style: SummaryStyle) =>
    style === "quick" ? "Quick newspaper summary" : style === "detailed" ? "Detailed newspaper digest" : "Topic-focused summary";

  const sectionCopy = {
    summaries: {
      eyebrow: "NEWSPAPER SUMMARIES",
      title: "Turn a newspaper PDF into a clear digest.",
      description: "Choose an uploaded newspaper, select your language and generate a clean overall summary or a more detailed digest.",
    },
    ask: {
      eyebrow: "ASK BHARATVOICE",
      title: "Ask questions about the newspaper.",
      description: "Explore stories in your preferred language. Answers are grounded in the uploaded newspaper and include page references.",
    },
    translate: {
      eyebrow: "MULTILINGUAL NEWS",
      title: "Read the news in your language.",
      description: "Translate classified news articles only. Advertisements and classifieds stay separate from the translated editorial text.",
    },
    video: {
      eyebrow: "VIDEO LEARNING",
      title: "Bring video lessons into your language.",
      description: "Create a dubbed copy of an educational video, or configure experimental live voice-over for a supported browser tab.",
    },
  }[initialSection];

  return (
    <div className="mx-auto w-full max-w-6xl space-y-5 pb-10">
      <header className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:flex-row sm:items-end sm:justify-between sm:p-7">
        <div className="max-w-3xl">
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-rose-600">{sectionCopy.eyebrow}</p>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">{sectionCopy.title}</h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">{sectionCopy.description}</p>
        </div>
        <Link href="/scan" className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800">
          <FileText size={16} /> Upload newspaper <ArrowRight size={14} />
        </Link>
      </header>

      {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}

      {initialSection !== "video" && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">SOURCE MATERIAL</p>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">Choose a newspaper to explore</h2>
              <p className="mt-1 text-sm text-slate-600">
                {initialSection === "ask" ? "Select up to five processed documents for one conversation." : "Select one processed document for this feature."}
              </p>
            </div>
            <Link href="/history" className="text-sm font-semibold text-rose-700 hover:text-rose-800">View all materials <ArrowRight className="ml-1 inline" size={13} /></Link>
          </div>
          {loading ? (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">Loading your newspaper library…</p>
          ) : readyDocuments.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-7 text-center">
              <FileText className="mx-auto text-slate-400" size={25} />
              <p className="mt-3 text-sm font-semibold text-slate-800">{pendingDocuments.length ? "Your newspaper is being processed" : "No processed newspapers yet"}</p>
              <p className="mt-1 text-sm text-slate-500">{pendingDocuments.length ? "Your uploaded files are saved. OCR will appear in this workspace as soon as the background worker finishes." : "Upload a newspaper PDF or scanned newspaper page. It will appear here once text extraction is complete."}</p>
              <Link href="/scan" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-slate-950 px-4 py-2 text-sm font-semibold text-white">Upload another file <ArrowRight size={14} /></Link>
            </div>
          ) : (
            <div className="grid gap-2 md:grid-cols-2">
              {readyDocuments.map((document) => {
                const selected = selectedIds.includes(document.id);
                return (
                  <label key={document.id} className={"flex min-w-0 cursor-pointer items-center gap-3 rounded-xl border p-3.5 transition " + (selected ? "border-rose-300 bg-rose-50/70" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50")}>
                    <input
                      type={initialSection === "ask" ? "checkbox" : "radio"}
                      name="newspaper-source"
                      checked={selected}
                      onChange={(event) => toggleDocument(document.id, event.target.checked)}
                      disabled={initialSection === "ask" && !selected && selectedIds.length >= 5}
                      className="h-4 w-4 accent-rose-600"
                    />
                    <span className="min-w-0 flex-1">
                      <strong className="block truncate text-sm text-slate-900">{document.original_filename}</strong>
                      <span className="mt-1 block text-xs text-slate-500">{document.page_count ?? 1} page(s) · {(document.size_bytes / 1024 / 1024).toFixed(1)} MB</span>
                    </span>
                    {selected && <span className="rounded-full bg-white px-2.5 py-1 text-[10px] font-semibold text-rose-700">Selected</span>}
                  </label>
                );
              })}
            </div>
          )}
          {!loading && pendingDocuments.length > 0 && <div className="mt-4 rounded-xl border border-blue-200 bg-blue-50 p-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-blue-800">EXTRACTION IN PROGRESS</p>
            <div className="mt-2 space-y-2">
              {pendingDocuments.map((document) => <div key={document.id} className="flex items-center justify-between gap-3 text-sm text-blue-950">
                <span className="min-w-0 truncate">{document.original_filename}</span>
                <span className="shrink-0 text-xs font-medium capitalize">{document.status === "queued" ? "Queued" : "Processing…"}</span>
              </div>)}
            </div>
            <p className="mt-2 text-xs leading-5 text-blue-800">This panel refreshes automatically. You can leave this page; the upload is safely stored while OCR runs in the background.</p>
          </div>}
          {!loading && failedDocuments.length > 0 && <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-rose-800">NEEDS ATTENTION</p>
            <div className="mt-2 space-y-3">
              {failedDocuments.map((document) => <div key={document.id} className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0"><strong className="block truncate text-sm text-rose-950">{document.original_filename}</strong><p className="mt-1 text-xs leading-5 text-rose-800">{document.error_message || "Text extraction failed."}</p></div>
                <button type="button" onClick={() => void retryDocumentOcr(document.id)} disabled={retryingDocumentId !== null} className="shrink-0 rounded-lg border border-rose-300 bg-white px-3 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-50">{retryingDocumentId === document.id ? "Queuing…" : "Retry OCR"}</button>
              </div>)}
            </div>
          </div>}
          {!loading && selectedIds.length === 0 && readyDocuments.length > 0 && <p className="mt-3 text-xs text-amber-700">Choose a source to enable this feature.</p>}
        </section>
      )}

      {initialSection === "summaries" && (
        <div className="grid gap-5 xl:grid-cols-[0.78fr_1.22fr]">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="flex items-start gap-3">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-rose-50 text-rose-700"><BookOpenText size={19} /></span>
              <div><h2 className="text-lg font-semibold text-slate-900">Choose your summary</h2><p className="mt-1 text-sm leading-5 text-slate-600">Get a quick overview or a detailed newspaper digest.</p></div>
            </div>
            <label className="mt-5 block text-sm font-medium text-slate-700">
              Output language
              <select value={responseLanguage} onChange={(event) => {
                setResponseLanguage(event.target.value);
                setSummary(null);
                setTranslatedDocument(null);
                setMessages([]);
              }} className="mt-2 w-full rounded-xl border border-slate-300 bg-white p-3 text-sm">
                {languages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
              </select>
            </label>
            {sourceLanguageNeedsConfirmation && <label className="mt-4 block text-sm font-medium text-slate-700">
              Confirm document language
              <select value={sourceLanguageOverride} onChange={(event) => setSourceLanguageOverride(event.target.value)} className="mt-2 w-full rounded-xl border border-amber-300 bg-white p-3 text-sm">
                <option value="">Choose the source language…</option>
                {languages.filter((language) => language.code !== "en" || primarySummaryDocument?.source_language === "en").map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
              </select>
              <span className="mt-2 block text-xs font-normal leading-5 text-amber-700">The page script is ambiguous, so BharatVoice will not guess the language. Confirm it to enable the correct local translation model.</span>
            </label>}
            <div className="mt-4 space-y-2">
              {(["quick", "detailed"] as const).map((style) => (
                <button key={style} type="button" onClick={() => void generateSummary(style)} disabled={!selectedIds.length || summaryBusy !== null || (sourceLanguageNeedsConfirmation && !sourceLanguageOverride)} className="flex w-full items-center justify-between rounded-xl border border-slate-200 px-4 py-3.5 text-left transition hover:border-rose-300 hover:bg-rose-50/60 disabled:cursor-not-allowed disabled:opacity-50">
                  <span><strong className="block text-sm font-semibold text-slate-900">{styleLabel(style)}</strong><span className="mt-1 block text-xs text-slate-500">{style === "quick" ? "Main headlines and essential facts" : style === "detailed" ? "Article-by-article context and details" : ""}</span></span>
                  <span className="ml-3 shrink-0 text-xs font-semibold text-rose-700">{summaryBusy === style ? "Generating…" : "Generate →"}</span>
                </button>
              ))}
            </div>
            {!selectedIds.length && <p className="mt-3 text-xs text-slate-500">Select one processed newspaper above to get started.</p>}
          </section>
          <section className="min-h-[420px] rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            {summary ? (
              <article>
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div><p className="text-xs font-semibold uppercase tracking-wider text-rose-700">{styleLabel(summary.summary_style)}</p><h2 className="mt-1 text-lg font-semibold text-slate-900">{summary.document_name}</h2></div>
                  <div className="flex flex-wrap items-center gap-2"><span className="rounded-full bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800">{languages.find((item) => item.code === summary.response_language)?.label ?? summary.response_language}</span><ReadAloudButton text={summary.summary} language={summary.response_language} /></div>
                </div>
                {summary.translation_applied === false && summary.requested_response_language && summary.requested_response_language !== summary.response_language && <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs leading-5 text-slate-600">Free offline notes stay in the source language ({languages.find((item) => item.code === summary.response_language)?.label ?? summary.response_language}). The requested language ({languages.find((item) => item.code === summary.requested_response_language)?.label ?? summary.requested_response_language}) was not translated.</p>}
                {summary.newspaper_warning && <p role="status" className="mt-3 rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-800">{summary.newspaper_warning}</p>}
                {summary.newspaper_classification && <section className="mt-4 rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Newspaper content separation</h3><span className="text-[10px] font-medium uppercase tracking-wide text-amber-700">Automatic candidates · verify</span></div>
                  <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <div className="rounded-lg bg-slate-50 p-3"><strong className="block text-lg text-slate-900">{summary.newspaper_classification.articles ?? 0}</strong><span className="text-[11px] text-slate-600">Article candidates</span></div>
                    <div className="rounded-lg bg-slate-50 p-3"><strong className="block text-lg text-slate-900">{summary.newspaper_classification.advertisements ?? 0}</strong><span className="text-[11px] text-slate-600">Ads</span></div>
                    <div className="rounded-lg bg-slate-50 p-3"><strong className="block text-lg text-slate-900">{summary.newspaper_classification.classifieds ?? 0}</strong><span className="text-[11px] text-slate-600">Classifieds</span></div>
                    <div className="rounded-lg bg-amber-50 p-3"><strong className="block text-lg text-amber-900">{summary.newspaper_classification.needs_review ?? 0}</strong><span className="text-[11px] text-amber-800">Needs review</span></div>
                  </div>
                  {Boolean(summary.newspaper_content?.articles?.length) && <details className="mt-3 rounded-lg border border-slate-200 p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-slate-800">View extracted article candidates ({(summary.newspaper_content?.articles?.length ?? 0)})</summary>
                    <div className="mt-3 space-y-3">{(summary.newspaper_content?.articles ?? []).slice(0, 30).map((article, index) => <div key={article.article_id ?? index} className="rounded-lg bg-slate-50 p-3"><div className="mb-1 flex items-center justify-between gap-2"><strong className="text-xs text-slate-800">{article.headline || "Article text"} · Page {article.page}</strong><span className="text-[10px] text-slate-500">{Math.round(article.confidence * 100)}% candidate confidence</span></div><p className="whitespace-pre-wrap text-xs leading-5 text-slate-700">{article.text.slice(0, 1800)}{article.text.length > 1800 ? "…" : ""}</p></div>)}</div>
                  </details>}
                  {Boolean(summary.newspaper_content?.advertisements?.length || summary.newspaper_content?.classifieds?.length) && <details className="mt-3 rounded-lg border border-slate-200 p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-slate-800">View separated advertisements and classifieds</summary>
                    <div className="mt-3 space-y-3">{[...(summary.newspaper_content?.advertisements ?? []), ...(summary.newspaper_content?.classifieds ?? [])].slice(0, 40).map((item, index) => <div key={item.block_id ?? index} className="rounded-lg bg-slate-50 p-3"><div className="mb-1 flex items-center justify-between gap-2"><span className="text-[10px] font-semibold uppercase text-rose-700">{item.classification?.kind ?? "advertisement"} · Page {item.page}</span><span className="text-[10px] text-slate-500">{Math.round((item.classification?.confidence ?? 0) * 100)}% confidence</span></div><p className="whitespace-pre-wrap text-xs leading-5 text-slate-700">{item.text}</p></div>)}</div>
                  </details>}
                  {Boolean(summary.newspaper_content?.advertisement_candidates?.length) && <details className="mt-2 rounded-lg border border-amber-200 p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-amber-900">Possible advertisements · manual review ({(summary.newspaper_content?.advertisement_candidates?.length ?? 0)})</summary>
                    <div className="mt-3 space-y-2">{(summary.newspaper_content?.advertisement_candidates ?? []).slice(0, 30).map((item, index) => <div key={item.block_id ?? index} className="rounded-lg bg-amber-50 p-3"><p className="mb-1 text-[10px] font-semibold uppercase text-amber-800">Page {item.page} · not confirmed</p><p className="whitespace-pre-wrap text-xs leading-5 text-slate-700">{item.text}</p></div>)}</div>
                  </details>}
                </section>}
                {Boolean(summary.local_ocr_review_regions || summary.visual_regions_needing_review) && <div className="alert alert-info mt-4" role="status">{summary.local_ocr_review_regions ?? summary.visual_regions_needing_review} OCR region(s) need a human check. {summary.visual_regions_analyzed ?? 0} local model interpretation(s) are unverified. No cloud vision API was called.</div>}
                {(summary.visual_model_status?.startsWith("unavailable:") || summary.visual_model_status === "not_configured") && <p role="status" className="mt-3 rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-800">Local image understanding model: {summary.visual_model_status}. Image and diagram regions are preserved for manual review; no hosted vision service was used.</p>}
                {(summary.math_model_status?.startsWith("unavailable:") || summary.math_model_status === "not_configured") && <p role="status" className="mt-2 rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-800">Local formula recognition model: {summary.math_model_status}. Original formula OCR is preserved for manual verification.</p>}
                {(summary.handwriting_model_status?.startsWith("unavailable:") || summary.handwriting_model_status === "not_configured") && <p role="status" className="mt-2 rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-800">Local handwriting model: {summary.handwriting_model_status}. The required local handwriting screen was unavailable for this document. Compare the original page image and reprocess after the document worker is healthy.</p>}
                {Boolean(summary.native_tables?.length) && <section className="mt-5 rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Tables extracted from PDF</h3><span className="text-xs text-slate-500">Local extraction · verify merged cells</span></div>
                  <div className="mt-3 space-y-4">{summary.native_tables?.map((table) => <div key={table.table_id} className="overflow-x-auto rounded-lg border border-slate-100">
                    <div className="bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700">Page {table.page} · {table.columns} columns</div>
                    <table className="min-w-full border-collapse text-left text-xs"><tbody>{table.rows.map((row, rowIndex) => <tr key={rowIndex} className="border-t border-slate-100">{row.map((cell, cellIndex) => rowIndex === 0 ? <th key={cellIndex} className="bg-slate-50 px-3 py-2 font-semibold text-slate-700">{cell}</th> : <td key={cellIndex} className="px-3 py-2 text-slate-700">{cell}</td>)}</tr>)}</tbody></table>
                    <p className="px-3 py-2 text-[11px] text-amber-700">{table.note}</p>
                  </div>)}</div>
                </section>}
                {Boolean(summary.formula_candidates?.length) && <section className="mt-5 rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Formula recognition candidates</h3><span className="text-xs text-slate-500">Unverified · check against source</span></div>
                  <div className="mt-3 space-y-3">
                    {summary.formula_candidates?.map((candidate, index) => <div key={candidate.region_id ?? index} className="rounded-lg border border-slate-100 p-3">
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><strong className="text-xs text-slate-700">Page {candidate.page ?? "—"}</strong><span className="text-xs text-slate-500">{candidate.independent_candidates_agree === true ? "Independent candidates agree (not proof)" : candidate.independent_candidates_agree === false ? "Candidates disagree · review" : "Single candidate · review"}</span></div>
                      {candidate.ocr_text && <p className="mb-2 text-xs text-slate-600">PaddleOCR-VL formula OCR · original output: <code className="break-words">{candidate.paddle_ocr_formula_text || candidate.ocr_text}</code></p>}
                      {candidate.pix2text_latex_candidate && <div className="mb-3 rounded-lg bg-slate-50 p-3"><p className="mb-2 text-xs font-medium text-slate-600">Pix2Text candidate · unverified</p><div className="overflow-x-auto"><MathExpression latex={candidate.pix2text_latex_candidate} displayMode /></div><button type="button" onClick={() => void speakMath(candidate.pix2text_latex_candidate!, (candidate.region_id ?? String(index)) + "-pix2text")} disabled={mathSpeechBusy !== null} className="mt-3 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50">{mathSpeechBusy === (candidate.region_id ?? String(index)) + "-pix2text" ? "Preparing audio…" : "Read Pix2Text formula aloud"}</button></div>}
                      {candidate.vision_latex_candidate && <div className="rounded-lg bg-slate-50 p-3"><p className="mb-2 text-xs font-medium text-slate-600">Vision model candidate · unverified</p><div className="overflow-x-auto"><MathExpression latex={candidate.vision_latex_candidate} displayMode /></div><button type="button" onClick={() => void speakMath(candidate.vision_latex_candidate!, (candidate.region_id ?? String(index)) + "-vision")} disabled={mathSpeechBusy !== null} className="mt-3 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50">{mathSpeechBusy === (candidate.region_id ?? String(index)) + "-vision" ? "Preparing audio…" : "Read vision formula aloud"}</button></div>}
                    </div>)}
                  </div>
                </section>}
                {false && summary.concept_map && <ConceptMapView map={summary.concept_map} />}
                {Boolean(summary.concept_map_warning) && <p className="mt-3 text-xs text-amber-700">Automatic concept maps are disabled in free offline mode to avoid inventing unsupported relationships.</p>}
                {Boolean(summary.visual_observations?.length) && <section className="mt-5 rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">OCR regions needing review</h3><span className="text-xs text-slate-500">Original OCR preserved · local candidates unverified</span></div>
                  <div className="mt-3 space-y-3">
                    {summary.visual_observations?.map((item, index) => <div key={item.region_id ?? index} className="rounded-lg border border-slate-100 p-3">
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">{item.detected_kind} · Page {item.page ?? "—"}</p>
                      {item.ocr_text && <p className="mt-2 text-xs text-slate-600">Original OCR text (preserved): <code className="break-words">{item.ocr_text}</code></p>}{item.ocr_confidence != null && <p className="mt-1 text-xs text-slate-500">OCR confidence: {Math.round(item.ocr_confidence * 100)}% · verify against the page</p>}
                      {item.transcription ? <div className="mt-2 rounded-lg bg-amber-50 p-3"><p className="text-[10px] font-semibold uppercase text-amber-800">{["formula", "mathematical_formula", "equation", "expression"].includes(item.detected_kind) ? "Math transcription candidate · unverified" : "Local handwriting transcription candidate · unverified"}</p><p className="mt-1 whitespace-pre-wrap text-sm leading-6 text-slate-800">{item.transcription}</p></div> : <p className="mt-2 text-xs text-amber-700">{["embedded_image_or_diagram", "vector_graphic_or_diagram", "image", "figure", "diagram", "chart", "graph", "illustration", "flowchart", "plot", "schematic", "infographic", "picture", "graphic"].includes(item.detected_kind) ? "Image/diagram region detected. A local vision description, when available, is only a candidate; inspect labels, arrows and values against the original page." : ["formula", "mathematical_formula", "equation", "expression"].includes(item.detected_kind) ? "Mathematical region detected. PaddleOCR-VL source text is preserved above; the Qwen LaTeX candidate was not available. Compare the original symbols with the source image." : "No local handwriting candidate is available for this region. Compare the original OCR text with the source image."}</p>}
                      {item.latex_candidate && <div className="mt-2 rounded-lg bg-slate-50 p-3"><p className="mb-2 text-[10px] font-semibold uppercase text-slate-500">Formula candidate · unverified</p><MathExpression latex={item.latex_candidate} displayMode /></div>}
                      {item.structural_description && <p className="mt-2 text-sm leading-6 text-slate-800">{item.structural_description}</p>}
                      {item.labels != null && <p className="mt-2 text-xs text-slate-600">Labels: {typeof item.labels === "string" ? item.labels : JSON.stringify(item.labels)}</p>}
                      {item.relationships != null && <p className="mt-2 text-xs text-slate-600">Relationships: {typeof item.relationships === "string" ? item.relationships : JSON.stringify(item.relationships)}</p>}
                      {item.uncertainties != null && <p className="mt-2 text-xs text-amber-700">Uncertainties: {typeof item.uncertainties === "string" ? item.uncertainties : JSON.stringify(item.uncertainties)}</p>}
                    </div>)}
                  </div>
                </section>}
                {false && summary.conceptual_explanation && <section className="mt-5 rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Concepts &amp; step-by-step derivations</h3><span className="text-xs text-slate-500">{summary.conceptual_claims_verified ? "Second-pass evidence review passed" : "Review required"}</span></div>
                  <div className="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-800">{summary.conceptual_explanation}</div>
                  {summary.conceptual_sources?.length ? <div className="mt-4 border-t border-slate-100 pt-3"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Supporting pages</p><div className="mt-2 flex flex-wrap gap-2">{summary.conceptual_sources.map((source) => <span key={source.reference_id} className="rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700">[S{source.reference_id}] Page {source.page_number ?? "—"}</span>)}</div></div> : null}
                  <p className="mt-3 text-xs leading-5 text-slate-500">The local tutor explains source-supported formula steps and visible symbols. The second model pass checks claim support and citations; it is an automated review aid, not a mathematical proof or a guarantee against hallucinations.</p>
                </section>}
                {summary.conceptual_review_warning && <p role="status" className="mt-3 rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-800">{summary.conceptual_review_warning}</p>}
                <div className="mt-4 space-y-3">{renderStudyNotes(summary.summary)}</div>
                <p className="mt-5 border-t border-slate-100 pt-3 text-xs leading-5 text-slate-500">{summary.characters_processed.toLocaleString()} characters processed · AI-generated news digest; verify important facts against the original newspaper pages.</p>
              </article>
            ) : summaryBusy ? (
              <div className="grid min-h-[360px] place-content-center text-center">
                <Sparkles className="mx-auto animate-pulse text-rose-500" size={28} />
                <h3 className="mt-3 text-base font-semibold text-slate-900">Generating {styleLabel(summaryBusy)}…</h3>
                <p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">Your extracted document text is ready. BharatVoice is preparing your newspaper digest now. Keep this page open until the summary appears.</p>
              </div>
            ) : (
              <div className="grid min-h-[360px] place-content-center text-center">
                <Sparkles className="mx-auto text-rose-500" size={28} />
                <h3 className="mt-3 text-base font-semibold text-slate-900">Your newspaper summary will appear here</h3>
                <p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">Choose a processed newspaper and a summary format. The digest stays connected to the original pages.</p>
              </div>
            )}
          </section>
        </div>
      )}

      {initialSection === "ask" && (
        <section className="flex min-h-[590px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 p-5 sm:p-6">
            <div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><MessageCircleQuestion size={19} /></span><div><h2 className="text-lg font-semibold text-slate-900">Ask BharatVoice about this newspaper</h2><p className="mt-1 text-sm text-slate-600">Answers are grounded in your selected material and include page references where available.</p></div></div>
          </div>
          <div className="flex-1 space-y-4 overflow-y-auto p-5 sm:p-6">
            {messages.length === 0 ? (
              <div className="mx-auto max-w-2xl rounded-xl bg-slate-50 p-5">
                <p className="text-sm font-semibold text-slate-900">What would you like to know about the news?</p>
                <p className="mt-1 text-sm text-slate-600">Ask in your preferred language or use your microphone.</p>
                <div className="mt-4 grid gap-2">
                  {suggestedQuestions.map((prompt) => <button key={prompt} type="button" disabled={!selectedIds.length} onClick={() => void askQuestion(prompt)} className="rounded-lg border border-slate-200 bg-white px-3 py-3 text-left text-sm text-slate-700 transition hover:border-rose-300 hover:bg-rose-50/50 disabled:opacity-50">{prompt}</button>)}
                </div>
              </div>
            ) : messages.map((message, index) => (
              <article key={index} className={"max-w-3xl rounded-xl p-4 " + (message.role === "user" ? "ml-auto bg-slate-100" : "mr-auto border border-slate-200 bg-white")}>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{message.role === "user" ? "You" : "BharatVoice"}</p>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-7 text-slate-800">{message.content}</p>{message.role === "assistant" && <div className="mt-3"><ReadAloudButton text={message.content} language={responseLanguage} /></div>}
                {message.sources && message.sources.length > 0 && <div className="mt-4 space-y-2 border-t border-slate-100 pt-3"><p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Source references</p>{message.sources.map((source) => <div key={source.reference_id} className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><strong className="text-slate-800">{source.evidence_type === "web" ? "[W" + (source.reference_id - 1000) + "] Web source" : "[S" + source.reference_id + "] " + (source.evidence_type === "visual" ? "Visual observation · unverified" : source.document_name || "Newspaper")}{source.page_number ? " · Page " + source.page_number : ""}</strong>{source.evidence_type === "web" && source.url ? <a href={source.url} target="_blank" rel="noreferrer" className="mt-1 block font-semibold text-rose-700 underline underline-offset-2">{source.title || source.document_name || source.url}</a> : null}<p className="mt-1 leading-5">{source.excerpt}</p></div>)}</div>}
              </article>
            ))}
            {chatBusy && <p className="text-sm text-slate-500">Finding relevant passages and preparing an answer…</p>}
            {messages.length > 0 && !chatBusy && <div className="flex flex-wrap gap-2">{followUps.map((prompt) => <button key={prompt} type="button" onClick={() => void askQuestion(prompt)} className="rounded-full border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50">{prompt}</button>)}</div>}
            {messages.length > 0 && <p className="text-[11px] leading-5 text-slate-500">A second local model pass filters claims without supporting citations. This is a review aid, not proof that every statement is true; check important steps and equations against the cited page.</p>}
          </div>
          <form onSubmit={(event) => { event.preventDefault(); void askQuestion(question); }} className="border-t border-slate-200 p-4 sm:p-5">
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} placeholder="Ask a question about an article or headline…" disabled={!selectedIds.length || chatBusy} className="w-full resize-y rounded-xl border border-slate-300 p-3 text-sm text-slate-900 outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100 disabled:bg-slate-50" />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><span className="text-xs text-slate-500">{selectedDocuments.length} newspaper(s) · Reply in {languages.find((item) => item.code === responseLanguage)?.label ?? responseLanguage}</span><div className="flex items-center gap-2"><VoiceQuestionButton language={responseLanguage} onTranscript={(transcript) => setQuestion((current) => current ? current + " " + transcript : transcript)} /><button type="submit" disabled={!question.trim() || !selectedIds.length || chatBusy} className="rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50">{chatBusy ? "Working…" : "Ask question"}</button></div></div>
          </form>
        </section>
      )}

      {initialSection === "translate" && (
        <div className="grid gap-5 xl:grid-cols-[0.72fr_1.28fr]">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><Languages size={19} /></span><div><h2 className="text-lg font-semibold text-slate-900">Translation settings</h2><p className="mt-1 text-sm text-slate-600">Choose the language for the translated text.</p></div></div>
            <label className="mt-5 block text-sm font-medium text-slate-700">Translate into
              <select value={responseLanguage} onChange={(event) => { setResponseLanguage(event.target.value); setTranslatedDocument(null); }} className="mt-2 w-full rounded-xl border border-slate-300 bg-white p-3 text-sm">
                {languages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
              </select>
            </label>
            <button type="button" onClick={() => void translateSelectedDocument()} disabled={!selectedIds.length || translationBusy} className="mt-4 w-full rounded-xl bg-slate-950 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50">{translationBusy ? "Translating document…" : "Translate selected document"}</button>
            <p className="mt-3 text-xs leading-5 text-slate-500">Only article candidates are sent to the offline IndicTrans2 translator; detected ads and classifieds are excluded. Ambiguous source languages require confirmation. No hosted translation API is called. Verify names, numbers and quotations against the original page.</p>
          </section>
          <section className="min-h-[360px] rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            {translatedDocument ? <><div className="border-b border-slate-100 pb-3"><p className="text-xs font-semibold uppercase tracking-wider text-rose-700">TRANSLATED MATERIAL</p><h2 className="mt-1 text-lg font-semibold text-slate-900">{languages.find((item) => item.code === responseLanguage)?.label ?? responseLanguage}</h2></div><div className="mt-3"><ReadAloudButton text={translatedDocument} language={responseLanguage} /></div><div className="mt-4 max-h-[600px] overflow-y-auto whitespace-pre-wrap text-sm leading-7 text-slate-800">{translatedDocument}</div></> : <div className="grid min-h-[320px] place-content-center text-center"><Languages className="mx-auto text-rose-500" size={28} /><h3 className="mt-3 text-base font-semibold text-slate-900">Your translation will appear here</h3><p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">Select a source document and destination language, then start the translation.</p></div>}
          </section>
        </div>
      )}

      {initialSection === "video" && (
        <div className="grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-rose-50 text-rose-700"><PlayCircle size={20} /></span><div><h2 className="text-lg font-semibold text-slate-900">Dub an educational video</h2><p className="mt-1 text-sm leading-6 text-slate-600">Upload a lecture and receive a dubbed video with the original visuals and translated speech.</p></div></div>
              <span className="rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">Paid provider processing</span>
            </div>
            <form onSubmit={submitVideoDubbing} className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-slate-700">Choose a video
                <input type="file" accept=".mp4,.mov,.mkv,.webm,.avi,.flv,.wmv,video/*" onChange={(event) => setVideoFile(event.target.files?.[0] ?? null)} className="mt-2 block w-full rounded-xl border border-slate-300 p-2.5 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium" />
              </label>
              {videoFile && <p className="text-xs text-slate-500">{videoFile.name} · {(videoFile.size / 1024 / 1024).toFixed(1)} MB</p>}
              <p className="text-xs leading-5 text-slate-500">MP4, MOV, MKV, WebM, AVI, FLV and WMV are accepted. Prototype upload limit: 100 MB. The source must contain audible speech.</p>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">Source language<select value={videoSourceLanguage} onChange={(event) => setVideoSourceLanguage(event.target.value)} className="mt-2 w-full rounded-xl border border-slate-300 bg-white p-3 text-sm">{dubbingLanguages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}</select></label>
                <label className="block text-sm font-medium text-slate-700">Dub into<select value={videoTargetLanguage} onChange={(event) => setVideoTargetLanguage(event.target.value)} className="mt-2 w-full rounded-xl border border-slate-300 bg-white p-3 text-sm">{dubbingLanguages.filter((language) => language.code !== videoSourceLanguage).map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}</select></label>
              </div>
              <label className="flex items-start gap-2 text-xs leading-5 text-slate-600"><input type="checkbox" checked={dubbingConsent} onChange={(event) => setDubbingConsent(event.target.checked)} className="mt-1 accent-rose-600" /><span>I understand that the third-party dubbing provider is paid and charges may apply based on video duration and target language.</span></label>
              <button type="submit" disabled={!videoFile || !dubbingConsent || dubbingBusy} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-950 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50">{dubbingBusy ? "Submitting video…" : "Submit video for dubbing"} <ArrowRight size={14} /></button>
            </form>
            {videoProject && <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4"><div className="flex flex-wrap items-center justify-between gap-2"><div><strong className="block text-sm text-slate-900">{videoProject.original_filename}</strong><span className="text-xs text-slate-500">{dubbingLanguages.find((language) => language.code === videoProject.target_language.split("-", 1)[0])?.label ?? videoProject.target_language} dub · {videoProject.status.replace("_", " ")}</span></div><span className="text-sm font-semibold tabular-nums text-slate-800">{videoProject.progress}%</span></div><div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-200"><div className="h-full rounded-full bg-rose-500 transition-all" style={{ width: videoProject.progress + "%" }} /></div><p className="mt-2 text-xs text-slate-600">{videoProject.current_step || "Waiting for status"}{["queued", "uploading", "processing"].includes(videoProject.status) ? " · Status refreshes automatically" : ""}</p>{videoProject.status === "failed" && videoProject.error_message && <p role="alert" className="mt-2 text-sm text-rose-700">{videoProject.error_message}</p>}{videoProject.status === "completed" && videoProject.preview_url && <div className="mt-4 space-y-3"><video controls preload="metadata" src={videoProject.preview_url} className="max-h-[420px] w-full rounded-xl bg-black" /><div className="flex flex-wrap gap-3 text-sm font-semibold">{videoProject.download_url && <a href={videoProject.download_url} download className="text-rose-700 underline underline-offset-4">Download dubbed video</a>}{videoProject.subtitle_url && <a href={videoProject.subtitle_url} className="text-rose-700 underline underline-offset-4">Download subtitles</a>}</div></div>}</div>}
          </section>
          <aside className="space-y-4">
            <section className="rounded-2xl border border-rose-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-rose-700">LIVE WHILE YOU WATCH · NO VIDEO UPLOAD</p>
                <span className="rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">Experimental</span>
              </div>
              <div className="mt-3 flex items-center gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><PlayCircle size={20} /></span>
                <h2 className="text-lg font-semibold text-slate-900">YouTube live voice-over</h2>
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-600">Play a YouTube lecture and hear its spoken content translated into your chosen language while you watch. BharatVoice captures audio from the selected tab, translates speech in segments and plays the translated voice through your speakers. You do not need to download or upload the video.</p>
              <ol className="mt-4 space-y-2 text-sm text-slate-700">
                <li className="flex gap-2"><span className="font-semibold text-rose-700">1.</span><span>Open a YouTube lecture and start playback.</span></li>
                <li className="flex gap-2"><span className="font-semibold text-rose-700">2.</span><span>Generate a temporary connection token in BharatVoice Settings.</span></li>
                <li className="flex gap-2"><span className="font-semibold text-rose-700">3.</span><span>Open the BharatVoice Live Chrome extension, choose your language and allow tab-audio processing.</span></li>
                <li className="flex gap-2"><span className="font-semibold text-rose-700">4.</span><span>Press <strong>Start live voice-over</strong>. You can close the popup while translated audio continues.</span></li>
              </ol>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link href="/settings#browser-live" className="inline-flex items-center gap-2 rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800">Generate connection token <ArrowRight size={14} /></Link>
                <a href="https://github.com/replyeshab/bharat-voice/tree/main/extension/chrome" target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50">Extension install guide <ArrowRight size={14} /></a>
              </div>
              <p className="mt-4 border-t border-slate-100 pt-3 text-xs leading-5 text-slate-500">The original tab speech is muted while voice-over is active and restored when you stop. Translation arrives in speech segments, so it may lag behind playback; exact lip-sync is not available yet. DRM-protected, restricted or unsupported playback modes may not expose audio.</p>
            </section>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-rose-700">YOUR VIDEO LIBRARY</p>
                  <h3 className="mt-1 text-base font-semibold text-slate-900">Saved live transcripts</h3>
                  <p className="mt-1 text-xs leading-5 text-slate-500">Finalized speech segments are saved when you consent to live voice-over. No raw tab audio or video file is stored.</p>
                </div>
                <button type="button" onClick={() => setSelectedVideoSessionId(null)} className="text-xs font-semibold text-rose-700 hover:underline">Clear selection</button>
              </div>
              {videoSessionsLoading && <p className="mt-4 text-sm text-slate-500">Loading saved transcripts…</p>}
              {!videoSessionsLoading && videoSessions.length === 0 && <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 p-4 text-sm leading-6 text-slate-600">No live transcripts saved yet. Start a YouTube voice-over from the Chrome extension; its finalized transcript segments will appear here.</div>}
              {videoSessions.length > 0 && <div className="mt-4 space-y-2">
                {videoSessions.map((item) => <button key={item.id} type="button" onClick={() => { setSelectedVideoSessionId(item.id); setVideoSummary(null); setVideoChatMessages([]); setVideoQuestion(""); }} className={`w-full rounded-xl border p-3 text-left transition ${selectedVideoSessionId === item.id ? "border-rose-300 bg-rose-50" : "border-slate-200 bg-white hover:bg-slate-50"}`}>
                  <div className="flex items-center justify-between gap-2"><strong className="truncate text-sm text-slate-900">{item.source_title}</strong><span className="shrink-0 rounded-full bg-slate-100 px-2 py-1 text-[10px] font-semibold uppercase text-slate-600">{item.status}</span></div>
                  <p className="mt-1 text-xs text-slate-500">{new Date(item.started_at).toLocaleString()} · {item.segment_count} segments · {item.target_language.toUpperCase()} voice-over{item.visual_consent ? " · visual analysis enabled" : ""}</p>
                </button>)}
              </div>}
              {videoSessionLoading && <p className="mt-4 text-sm text-slate-500">Loading transcript segments…</p>}
              {selectedVideoSession && <div className="mt-5 border-t border-slate-100 pt-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div><h4 className="text-sm font-semibold text-slate-900">{selectedVideoSession.source_title}</h4><p className="mt-1 text-xs text-slate-500">{selectedVideoSession.segments.length} loaded of {selectedVideoSession.segment_count} segments · {selectedVideoSession.status}</p></div>
                  <button type="button" onClick={() => void deleteVideoTranscript(selectedVideoSession.id)} className="text-xs font-semibold text-rose-700 hover:underline">Delete transcript</button>
                </div>
                <label className="mt-4 block text-xs font-medium text-slate-600">Summary language
                  <select value={responseLanguage} onChange={(event) => { setResponseLanguage(event.target.value); setVideoSummary(null); }} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2 text-sm">
                    {languages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
                  </select>
                </label>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  {(["quick", "detailed", "exam"] as SummaryStyle[]).map((style) => <button key={style} type="button" onClick={() => void generateVideoSummary(style)} disabled={!selectedVideoSession.segment_count || videoSummaryBusy !== null} className="rounded-lg bg-slate-950 px-2 py-2 text-xs font-semibold capitalize text-white hover:bg-slate-800 disabled:opacity-50">{videoSummaryBusy === style ? "Working…" : style}</button>)}
                </div>
                {videoSummary && <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between gap-2"><strong className="text-sm text-slate-900">Video study summary</strong><span className="text-[10px] uppercase text-slate-500">{videoSummary.summary_style}</span></div>
                  {videoSummary.concept_map && <ConceptMapView map={videoSummary.concept_map} showSourcePages={false} />}
                  {Boolean(videoSummary.concept_map_warning) && <p className="mt-3 text-xs text-amber-700">The transcript summary is ready, but its concept map could not be generated.</p>}
                  <div className="mt-3 space-y-3">{renderStudyNotes(videoSummary.summary)}</div>
                  <p className="mt-3 border-t border-slate-200 pt-2 text-[11px] leading-5 text-slate-500">{videoSummary.segments_processed} segments summarized. {videoSummary.timestamp_note}</p>
                  <details className="mt-3 text-xs text-slate-600"><summary className="cursor-pointer font-semibold">Show source-time references</summary><div className="mt-2 max-h-32 space-y-1 overflow-y-auto">{videoSummary.reference_timestamps.map((reference) => <p key={reference.reference}>[S{reference.reference}] {reference.video_start && reference.video_end ? `Video ~${reference.video_start}–${reference.video_end}` : `Audio ${reference.audio_start}–${reference.audio_end}`}</p>)}</div></details>
                </div>}
                <div className="mt-4 max-h-[480px] space-y-3 overflow-y-auto border-t border-slate-100 pt-4">
                  {selectedVideoSession.segments.map((segment) => <article key={segment.id} className="border-b border-slate-100 pb-3 last:border-b-0">
                    <div className="mb-1 flex items-center justify-between gap-2"><span className="text-[10px] font-semibold uppercase text-slate-500">{segment.source_language === "visual" ? "Visual frame analysis · unverified" : `Segment ${segment.sequence_index + 1}`}</span><time className="text-[10px] tabular-nums text-slate-500">{segment.video_start && segment.video_end ? `Video ~${segment.video_start} – ${segment.video_end}` : segment.audio_start ? `Audio ${segment.audio_start}${segment.audio_end ? ` – ${segment.audio_end}` : ""}` : "Time unavailable"}</time></div>
                    <p className="whitespace-pre-wrap text-xs leading-5 text-slate-800">{segment.source_text}</p>
                    {segment.translated_text && <p className="mt-1 whitespace-pre-wrap text-xs leading-5 text-rose-800">{segment.translated_text}</p>}
                  </article>)}
                </div>
                <section className="mt-5 border-t border-slate-100 pt-4">
                  <div><h4 className="text-sm font-semibold text-slate-900">Ask this video lesson</h4><p className="mt-1 text-xs leading-5 text-slate-500">Answers use saved speech transcripts and optional sampled-frame observations, citing approximate video-time references when available.</p></div>
                  {videoChatMessages.length > 0 && <div className="mt-3 max-h-[360px] space-y-3 overflow-y-auto">
                    {videoChatMessages.map((message, index) => <article key={index} className={message.role === "user" ? "ml-6 rounded-xl bg-slate-100 p-3" : "mr-2 rounded-xl border border-slate-200 bg-white p-3"}>
                      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">{message.role === "user" ? "YOU" : "BHARATVOICE"}</p>
                      <p className="whitespace-pre-wrap text-sm leading-6 text-slate-800">{message.content}</p>
                      {message.sources && message.sources.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{message.sources.map((source) => <span key={source.reference_id} className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[10px] font-medium text-rose-800">[S{source.reference_id}] {source.video_start && source.video_end ? `~${source.video_start}–${source.video_end}` : source.audio_start ? `Audio ${source.audio_start}${source.audio_end ? `–${source.audio_end}` : ""}` : "Time unavailable"}</span>)}</div>}
                    </article>)}
                  </div>}
                  <form onSubmit={(event) => void askVideoQuestion(event)} className="mt-3 space-y-2">
                    <textarea value={videoQuestion} onChange={(event) => setVideoQuestion(event.target.value)} rows={3} maxLength={1600} placeholder="Ask about a concept, formula or explanation from the lesson…" className="w-full resize-y rounded-xl border border-slate-300 bg-white p-3 text-sm text-slate-800 placeholder:text-slate-400" />
                    <button type="submit" disabled={!videoQuestion.trim() || videoChatBusy || !selectedVideoSession.segment_count} className="w-full rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50">{videoChatBusy ? "Checking transcript evidence…" : "Ask from this transcript"}</button>
                  </form>
                  {videoChatMessages.some((message) => message.role === "assistant") && <p className="mt-2 text-[10px] leading-5 text-slate-500">Model-assisted claim verification is not a formal proof. Review important claims against the transcript and original video.</p>}
                </section>
                <p className="mt-3 text-[11px] leading-5 text-amber-700">{selectedVideoSession.timestamp_note}</p>
              </div>}
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}