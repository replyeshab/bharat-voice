"use client";

import Link from "next/link";
import { ArrowRight, BookOpenText, FileText, Languages, MessageCircleQuestion, PlayCircle, Sparkles } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError, type DocumentRecord } from "@/lib/api";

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

type SummaryResult = {
  summary: string;
  summary_style: SummaryStyle;
  response_language: string;
  document_name: string;
  characters_processed: number;
};

type DocumentDetail = {
  id: string;
  filename: string;
  status: string;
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
  { code: "bn", label: "বাংলা · Bengali" },
  { code: "hi", label: "हिन्दी · Hindi" },
  { code: "ta", label: "தமிழ் · Tamil" },
  { code: "te", label: "తెలుగు · Telugu" },
  { code: "mr", label: "मराठी · Marathi" },
  { code: "gu", label: "ગુજરાતી · Gujarati" },
  { code: "kn", label: "ಕನ್ನಡ · Kannada" },
  { code: "ml", label: "മലയാളം · Malayalam" },
  { code: "or", label: "ଓଡ଼ିଆ · Odia" },
  { code: "pa", label: "ਪੰਜਾਬੀ · Punjabi" },
];

const suggestedQuestions = [
  "Explain the central concept in simple language.",
  "Walk me through the most important formula step by step.",
  "Give me a practical example based on this material.",
];

const followUps = [
  "Explain that more simply.",
  "Give me a worked example.",
  "Break the explanation down step by step.",
];

function renderInlineMarkdown(value: string, keyPrefix: string): ReactNode[] {
  return value.split(/(\*\*[^*]+\*\*|`[^\`]+`)/g).filter(Boolean).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={keyPrefix + "-b-" + index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={keyPrefix + "-c-" + index} className="rounded bg-slate-100 px-1 py-0.5 text-[0.92em]">{part.slice(1, -1)}</code>;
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

export type LearningSection = "summaries" | "ask" | "translate" | "video";

export function LearningWorkspace({ initialDocumentId, initialSection = "summaries" }: { initialDocumentId?: string; initialSection?: LearningSection }) {
  const requestedDocumentId = initialDocumentId ?? null;
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoSourceLanguage, setVideoSourceLanguage] = useState("en");
  const [videoTargetLanguage, setVideoTargetLanguage] = useState("bn");
  const [dubbingConsent, setDubbingConsent] = useState(false);
  const [dubbingBusy, setDubbingBusy] = useState(false);
  const [videoProject, setVideoProject] = useState<DubbingProject | null>(null);
  const [sourceLanguage, setSourceLanguage] = useState("en");
  const [ocrProvider, setOcrProvider] = useState("google_vision");
  const [consent, setConsent] = useState(false);
  const [responseLanguage, setResponseLanguage] = useState("bn");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [summary, setSummary] = useState<SummaryResult | null>(null);
  const [summaryBusy, setSummaryBusy] = useState<SummaryStyle | null>(null);
  const [translatedDocument, setTranslatedDocument] = useState<string | null>(null);
  const [translationBusy, setTranslationBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedDocuments = useMemo(
    () => documents.filter((document) => selectedIds.includes(document.id)),
    [documents, selectedIds],
  );
  const readyDocuments = useMemo(
    () => documents.filter((document) => document.status === "completed"),
    [documents],
  );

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
      setError(caught instanceof Error ? caught.message : "Could not load your learning library.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  useEffect(() => {
    if (loading || !requestedDocumentId || !documents.some((document) => document.id === requestedDocumentId && document.status === "completed")) return;
    setSelectedIds([requestedDocumentId]);
    setSummary(null);
    setTranslatedDocument(null);
    setMessages([]);
  }, [documents, loading, requestedDocumentId]);

  useEffect(() => {
    if (videoTargetLanguage !== videoSourceLanguage) return;
    const alternative = dubbingLanguages.find((language) => language.code !== videoSourceLanguage);
    if (alternative) setVideoTargetLanguage(alternative.code);
  }, [videoSourceLanguage, videoTargetLanguage]);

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
    if (checked && !selectedIds.includes(id) && selectedIds.length >= 5) {
      setError("Choose up to five learning documents in one Q&A session.");
      return;
    }
    setError("");
    setNotice("");
    setSummary(null);
    setTranslatedDocument(null);
    setMessages([]);
    setSelectedIds((current) => checked
      ? current.includes(id) ? current : [...current, id]
      : current.filter((value) => value !== id));
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!uploadFile) {
      setError("Choose a PDF or scanned page first.");
      return;
    }
    if (!consent) {
      setError("Confirm that the selected cloud OCR provider may process this file.");
      return;
    }
    setUploading(true);
    setError("");
    setNotice("");
    try {
      const form = new FormData();
      form.append("file", uploadFile);
      form.append("source_language", sourceLanguage);
      form.append("paid_ocr_consent", "true");
      form.append("ocr_mode", "document");
      form.append("ocr_provider", ocrProvider);
      const document = await api<DocumentRecord>("/documents", { method: "POST", body: form });
      setUploadFile(null);
      setConsent(false);
      await loadDocuments();
      if (document.status === "completed") {
        setSelectedIds([document.id]);
        setNotice("Your learning material is ready. You can now generate a study summary or ask questions.");
      } else if (document.status === "failed") {
        setError(document.error_message || "Document processing failed. Check the OCR provider configuration.");
      } else {
        setNotice("Your file was uploaded and is being processed. Refresh the library in a moment.");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not upload this learning material.");
    } finally {
      setUploading(false);
    }
  }

  async function generateSummary(style: SummaryStyle) {
    const documentId = selectedIds[0];
    if (!documentId) {
      setError("Select one completed learning document before generating a summary.");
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
        }),
      });
      setSummary(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not generate the study summary.");
    } finally {
      setSummaryBusy(null);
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
      setError("Select one completed learning document before translating.");
      return;
    }
    setTranslationBusy(true);
    setError("");
    setNotice("");
    setTranslatedDocument(null);
    try {
      const document = await api<DocumentDetail>("/documents/" + documentId);
      if (!document.ocr_text?.trim()) {
        throw new Error("The selected document does not contain readable extracted text.");
      }
      const source = (document.detected_language || document.source_language || "en").toLowerCase().split("-", 1)[0];
      if (source === responseLanguage) {
        throw new Error("The document is already in the selected output language. Choose a different language.");
      }
      const result = await api<{ translated_text: string }>("/ai/translate", {
        method: "POST",
        body: JSON.stringify({
          text: document.ocr_text,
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
        setError("The learning assistant needs the language-model provider to be configured on the backend.");
      } else {
        setError(caught instanceof Error ? caught.message : "The learning assistant could not answer.");
      }
    } finally {
      setChatBusy(false);
    }
  }

  const styleLabel = (style: SummaryStyle) =>
    style === "quick" ? "Quick Revision" : style === "detailed" ? "Detailed Concept Summary" : "Exam-Oriented Summary";

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 pb-10">
      <header className="flex flex-col gap-3 border-b border-slate-200 pb-6 md:flex-row md:items-end md:justify-between">
        <div>
          <div className="mb-2 text-xs font-semibold uppercase tracking-[0.22em] text-indigo-600">BHARATVOICE · LEARNING STUDIO</div>
          <h1 className="text-3xl font-semibold tracking-tight text-slate-950 md:text-4xl">Learn in the language you understand best.</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-600">
            Upload class notes, textbook chapters, assignments or PDFs. Create structured study notes and ask questions grounded in the selected pages.
          </p>
        </div>
        <div className="rounded-xl bg-indigo-50 px-4 py-3 text-sm text-indigo-900">
          <strong>Video learning</strong>
          <p className="mt-1 max-w-xs text-indigo-800">Study documents in one workspace. Translate supported video tabs with the Chrome extension; timestamped video summaries and Q&A are the next integration milestone.</p>
        </div>
      </header>

      {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">BharatVoice Live · Video dubbing</p>
            <h2 className="mt-1 text-xl font-semibold text-slate-900">Translate an educational video</h2>
            <p className="mt-1 max-w-3xl text-sm text-slate-600">Upload a lecture video and receive a dubbed MP4 with the original visuals and translated speech. For YouTube and supported coaching websites, connect the Chrome extension in <a className="font-semibold text-indigo-700 underline underline-offset-2" href="/settings">Settings</a> to hear translated speech while the tab plays.</p>
          </div>
          <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800">Paid provider processing</span>
        </div>
        <form onSubmit={submitVideoDubbing} className="mt-4 grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <div className="space-y-3">
            <label className="block text-sm font-medium text-slate-700">
              Educational video
              <input
                type="file"
                accept=".mp4,.mov,.mkv,.webm,.avi,.flv,.wmv,video/*"
                onChange={(event) => setVideoFile(event.target.files?.[0] ?? null)}
                className="mt-2 block w-full rounded-lg border border-slate-300 p-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium"
              />
            </label>
            {videoFile && <p className="text-xs text-slate-500">{videoFile.name} · {(videoFile.size / 1024 / 1024).toFixed(1)} MB</p>}
            <p className="text-xs text-slate-500">Supported formats: MP4, MOV, MKV, WebM, AVI, FLV and WMV. Prototype upload limit: 100 MB. The source must contain audible speech.</p>
          </div>
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
              <label className="block text-sm font-medium text-slate-700">
                Source language
                <select value={videoSourceLanguage} onChange={(event) => setVideoSourceLanguage(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5">
                  {dubbingLanguages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Dub into
                <select value={videoTargetLanguage} onChange={(event) => setVideoTargetLanguage(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5">
                  {dubbingLanguages.filter((language) => language.code !== videoSourceLanguage).map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
                </select>
              </label>
            </div>
            <label className="flex items-start gap-2 text-xs leading-5 text-slate-600">
              <input type="checkbox" checked={dubbingConsent} onChange={(event) => setDubbingConsent(event.target.checked)} className="mt-1" />
              I understand that Sarvam Dubbing is a paid third-party service and charges depend on source duration, target languages, and my provider plan.
            </label>
            <button type="submit" disabled={!videoFile || !dubbingConsent || dubbingBusy} className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
              {dubbingBusy ? "Submitting video…" : "Submit video for dubbing"}
            </button>
          </div>
        </form>
        {videoProject && (
          <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <strong className="block text-sm text-slate-900">{videoProject.original_filename}</strong>
                <span className="text-xs text-slate-500">{dubbingLanguages.find((language) => language.code === videoProject.target_language.split("-", 1)[0])?.label ?? videoProject.target_language} dub · {videoProject.status.replace("_", " ")}</span>
              </div>
              <span className="text-sm font-semibold tabular-nums text-slate-800">{videoProject.progress}%</span>
            </div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-200">
              <div className="h-full rounded-full bg-indigo-600 transition-all" style={{ width: videoProject.progress + "%" }} />
            </div>
            <p className="mt-2 text-xs text-slate-600">{videoProject.current_step || "Waiting for status"}{["queued", "uploading", "processing"].includes(videoProject.status) ? " · Status refreshes automatically" : ""}</p>
            {videoProject.status === "failed" && videoProject.error_message && <p role="alert" className="mt-2 text-sm text-rose-700">{videoProject.error_message}</p>}
            {videoProject.status === "completed" && videoProject.preview_url && (
              <div className="mt-4 space-y-3">
                <video controls preload="metadata" src={videoProject.preview_url} className="max-h-[420px] w-full rounded-xl bg-black" />
                <div className="flex flex-wrap gap-3 text-sm font-semibold">
                  {videoProject.download_url && <a href={videoProject.download_url} download className="text-indigo-700 underline underline-offset-4">Download dubbed video</a>}
                  {videoProject.subtitle_url && <a href={videoProject.subtitle_url} className="text-indigo-700 underline underline-offset-4">Download subtitles</a>}
                </div>
              </div>
            )}
          </div>
        )}
        <p className="mt-3 text-xs leading-5 text-slate-500">This workflow handles uploaded videos. Live translation of supported video playback is a separate milestone and is not yet available.</p>
      </section>

      <div className="grid gap-6 lg:grid-cols-[0.85fr_1.15fr]">
        <section className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">01 · Learning library</p>
              <h2 className="mt-1 text-xl font-semibold text-slate-900">Add learning material</h2>
              <p className="mt-1 text-sm text-slate-600">PDF textbooks, lecture notes, and scanned pages are supported in this prototype.</p>
            </div>
            <form onSubmit={handleUpload} className="space-y-3">
              <label className="block text-sm font-medium text-slate-700">
                Select a file
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
                  onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)}
                  className="mt-2 block w-full rounded-lg border border-slate-300 p-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium"
                />
              </label>
              {uploadFile && <p className="text-xs text-slate-500">{uploadFile.name} · {(uploadFile.size / 1024 / 1024).toFixed(1)} MB</p>}
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  Source language
                  <select value={sourceLanguage} onChange={(event) => setSourceLanguage(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5">
                    {languages.map((language) => <option key={language.code} value={language.code}>{language.label}</option>)}
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  OCR provider
                  <select value={ocrProvider} onChange={(event) => setOcrProvider(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5">
                    <option value="google_vision">Google Cloud Vision</option>
                    <option value="bodhan">Bodhan IndicOCR</option>
                  </select>
                </label>
              </div>
              <label className="flex items-start gap-2 text-xs leading-5 text-slate-600">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} className="mt-1" />
                I understand that the selected cloud OCR provider will process this file and may consume provider credits.
              </label>
              <button type="submit" disabled={uploading || !uploadFile || !consent} className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
                {uploading ? "Uploading and extracting text…" : "Upload learning material"}
              </button>
            </form>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">02 · Select sources</p>
                <h2 className="mt-1 text-xl font-semibold text-slate-900">Your documents</h2>
              </div>
              <button type="button" onClick={() => void loadDocuments()} disabled={loading} className="text-sm font-medium text-indigo-700 disabled:opacity-50">
                {loading ? "Loading…" : "Refresh"}
              </button>
            </div>
            {loading ? <p className="py-5 text-sm text-slate-500">Loading your library…</p> : readyDocuments.length === 0 ? (
              <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">No processed learning documents yet. Upload a PDF or scanned page above.</p>
            ) : (
              <div className="space-y-2">
                {readyDocuments.map((document) => {
                  const selected = selectedIds.includes(document.id);
                  const sectionCopy = {
    summaries: {
      eyebrow: "STUDY SUMMARIES",
      title: "Turn your notes into clear study material.",
      description: "Choose a source, set your language, and generate quick revision notes, detailed explanations, or exam-focused summaries.",
    },
    ask: {
      eyebrow: "ASK YOUR MATERIALS",
      title: "Understand the parts that confuse you.",
      description: "Ask questions against your selected notes and PDFs. Answers include source references so you can check the original material.",
    },
    translate: {
      eyebrow: "TRANSLATE",
      title: "Learn without the language barrier.",
      description: "Translate extracted text from a selected document into the language you are most comfortable studying in.",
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
          <FileText size={16} /> Upload notes <ArrowRight size={14} />
        </Link>
      </header>

      {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}

      {initialSection !== "video" && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">SOURCE MATERIAL</p>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">Choose what you want to study</h2>
              <p className="mt-1 text-sm text-slate-600">
                {initialSection === "ask" ? "Select up to five processed documents for one conversation." : "Select one processed document for this feature."}
              </p>
            </div>
            <Link href="/history" className="text-sm font-semibold text-rose-700 hover:text-rose-800">View all materials <ArrowRight className="ml-1 inline" size={13} /></Link>
          </div>
          {loading ? (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">Loading your study library…</p>
          ) : readyDocuments.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-7 text-center">
              <FileText className="mx-auto text-slate-400" size={25} />
              <p className="mt-3 text-sm font-semibold text-slate-800">No processed notes yet</p>
              <p className="mt-1 text-sm text-slate-500">Upload a PDF or scanned page. It will appear here once text extraction is complete.</p>
              <Link href="/scan" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-slate-950 px-4 py-2 text-sm font-semibold text-white">Upload your first file <ArrowRight size={14} /></Link>
            </div>
          ) : (
            <div className="grid gap-2 md:grid-cols-2">
              {readyDocuments.map((document) => {
                const selected = selectedIds.includes(document.id);
                return (
                  <label key={document.id} className={"flex min-w-0 cursor-pointer items-center gap-3 rounded-xl border p-3.5 transition " + (selected ? "border-rose-300 bg-rose-50/70" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50")}>
                    <input
                      type={initialSection === "ask" ? "checkbox" : "radio"}
                      name="learning-source"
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
          {!loading && selectedIds.length === 0 && readyDocuments.length > 0 && <p className="mt-3 text-xs text-amber-700">Choose a source to enable this feature.</p>}
        </section>
      )}

      {initialSection === "summaries" && (
        <div className="grid gap-5 xl:grid-cols-[0.78fr_1.22fr]">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="flex items-start gap-3">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-rose-50 text-rose-700"><BookOpenText size={19} /></span>
              <div><h2 className="text-lg font-semibold text-slate-900">Choose your study format</h2><p className="mt-1 text-sm leading-5 text-slate-600">Generate notes for the way you want to learn or revise.</p></div>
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
            <div className="mt-4 space-y-2">
              {(["quick", "detailed", "exam"] as const).map((style) => (
                <button key={style} type="button" onClick={() => void generateSummary(style)} disabled={!selectedIds.length || summaryBusy !== null} className="flex w-full items-center justify-between rounded-xl border border-slate-200 px-4 py-3.5 text-left transition hover:border-rose-300 hover:bg-rose-50/60 disabled:cursor-not-allowed disabled:opacity-50">
                  <span><strong className="block text-sm font-semibold text-slate-900">{styleLabel(style)}</strong><span className="mt-1 block text-xs text-slate-500">{style === "quick" ? "Key ideas for a fast review" : style === "detailed" ? "Concepts explained in more depth" : "Prioritize exam-ready concepts and revision"}</span></span>
                  <span className="ml-3 shrink-0 text-xs font-semibold text-rose-700">{summaryBusy === style ? "Generating…" : "Generate →"}</span>
                </button>
              ))}
            </div>
            {!selectedIds.length && <p className="mt-3 text-xs text-slate-500">Select one processed document above to get started.</p>}
          </section>
          <section className="min-h-[420px] rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            {summary ? (
              <article>
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div><p className="text-xs font-semibold uppercase tracking-wider text-rose-700">{styleLabel(summary.summary_style)}</p><h2 className="mt-1 text-lg font-semibold text-slate-900">{summary.document_name}</h2></div>
                  <span className="rounded-full bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800">{languages.find((item) => item.code === summary.response_language)?.label ?? summary.response_language}</span>
                </div>
                <div className="mt-4 space-y-3">{renderStudyNotes(summary.summary)}</div>
                <p className="mt-5 border-t border-slate-100 pt-3 text-xs leading-5 text-slate-500">{summary.characters_processed.toLocaleString()} characters processed · AI-generated study aid; verify equations and important facts against the original material.</p>
              </article>
            ) : (
              <div className="grid min-h-[360px] place-content-center text-center">
                <Sparkles className="mx-auto text-rose-500" size={28} />
                <h3 className="mt-3 text-base font-semibold text-slate-900">Your study notes will appear here</h3>
                <p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">Choose a processed document and a summary format. The generated notes will stay connected to the selected source.</p>
              </div>
            )}
          </section>
        </div>
      )}

      {initialSection === "ask" && (
        <section className="flex min-h-[590px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 p-5 sm:p-6">
            <div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><MessageCircleQuestion size={19} /></span><div><h2 className="text-lg font-semibold text-slate-900">Ask your study assistant</h2><p className="mt-1 text-sm text-slate-600">Answers are grounded in your selected material and include page references where available.</p></div></div>
          </div>
          <div className="flex-1 space-y-4 overflow-y-auto p-5 sm:p-6">
            {messages.length === 0 ? (
              <div className="mx-auto max-w-2xl rounded-xl bg-slate-50 p-5">
                <p className="text-sm font-semibold text-slate-900">What are you trying to understand?</p>
                <p className="mt-1 text-sm text-slate-600">Choose one of these prompts or write your own question below.</p>
                <div className="mt-4 grid gap-2">
                  {suggestedQuestions.map((prompt) => <button key={prompt} type="button" disabled={!selectedIds.length} onClick={() => void askQuestion(prompt)} className="rounded-lg border border-slate-200 bg-white px-3 py-3 text-left text-sm text-slate-700 transition hover:border-rose-300 hover:bg-rose-50/50 disabled:opacity-50">{prompt}</button>)}
                </div>
              </div>
            ) : messages.map((message, index) => (
              <article key={index} className={"max-w-3xl rounded-xl p-4 " + (message.role === "user" ? "ml-auto bg-slate-100" : "mr-auto border border-slate-200 bg-white")}>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{message.role === "user" ? "You" : "BharatVoice"}</p>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-7 text-slate-800">{message.content}</p>
                {message.sources && message.sources.length > 0 && <div className="mt-4 space-y-2 border-t border-slate-100 pt-3"><p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Source references</p>{message.sources.map((source) => <div key={source.reference_id} className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><strong className="text-slate-800">[S{source.reference_id}] {source.document_name || "Learning material"}{source.page_number ? " · Page " + source.page_number : ""}</strong><p className="mt-1 leading-5">{source.excerpt}</p></div>)}</div>}
              </article>
            ))}
            {chatBusy && <p className="text-sm text-slate-500">Finding relevant passages and preparing an answer…</p>}
            {messages.length > 0 && !chatBusy && <div className="flex flex-wrap gap-2">{followUps.map((prompt) => <button key={prompt} type="button" onClick={() => void askQuestion(prompt)} className="rounded-full border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50">{prompt}</button>)}</div>}
          </div>
          <form onSubmit={(event) => { event.preventDefault(); void askQuestion(question); }} className="border-t border-slate-200 p-4 sm:p-5">
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} placeholder="Ask about a concept, formula, definition, or example…" disabled={!selectedIds.length || chatBusy} className="w-full resize-y rounded-xl border border-slate-300 p-3 text-sm text-slate-900 outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100 disabled:bg-slate-50" />
            <div className="mt-3 flex items-center justify-between gap-3"><span className="text-xs text-slate-500">{selectedDocuments.length} source(s) · Reply in {languages.find((item) => item.code === responseLanguage)?.label ?? responseLanguage}</span><button type="submit" disabled={!question.trim() || !selectedIds.length || chatBusy} className="rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50">{chatBusy ? "Working…" : "Ask question"}</button></div>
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
            <p className="mt-3 text-xs leading-5 text-slate-500">Translation uses the configured language provider and may consume provider credits. Check technical terms, equations and names against the original.</p>
          </section>
          <section className="min-h-[360px] rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            {translatedDocument ? <><div className="border-b border-slate-100 pb-3"><p className="text-xs font-semibold uppercase tracking-wider text-rose-700">TRANSLATED MATERIAL</p><h2 className="mt-1 text-lg font-semibold text-slate-900">{languages.find((item) => item.code === responseLanguage)?.label ?? responseLanguage}</h2></div><div className="mt-4 max-h-[600px] overflow-y-auto whitespace-pre-wrap text-sm leading-7 text-slate-800">{translatedDocument}</div></> : <div className="grid min-h-[320px] place-content-center text-center"><Languages className="mx-auto text-rose-500" size={28} /><h3 className="mt-3 text-base font-semibold text-slate-900">Your translation will appear here</h3><p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">Select a source document and destination language, then start the translation.</p></div>}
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
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"><p className="text-xs font-semibold uppercase tracking-wider text-slate-500">BROWSER EXTENSION</p><div className="mt-3 flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><PlayCircle size={19} /></span><h2 className="text-lg font-semibold text-slate-900">Live video voice-over</h2></div><p className="mt-3 text-sm leading-6 text-slate-600">The Chrome extension can translate speech from a supported browser tab in segments. This is experimental; timing and synchronization can vary, and DRM-protected or unsupported sites may not work.</p><Link href="/settings" className="mt-4 inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50">Set up browser extension <ArrowRight size={14} /></Link></section>
            <section className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-5"><p className="text-xs font-semibold uppercase tracking-wider text-slate-500">COMING NEXT</p><h3 className="mt-2 text-base font-semibold text-slate-900">Video notes and Q&A</h3><p className="mt-1 text-sm leading-6 text-slate-600">Timestamped transcripts, searchable lecture notes, video summaries and source-linked Q&A are planned as the next video-learning integration. They are not available yet.</p></section>
          </aside>
        </div>
      )}
    </div>
  );
}
}
