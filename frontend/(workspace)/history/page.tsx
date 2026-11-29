"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, FileText, Languages, RefreshCw, Trash2 } from "lucide-react";
import { PageTitle, StatusPill, EmptyState } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";
import { languageOptions } from "@/lib/languages";

type TranslationRecord = {
  id: string;
  document_id: string | null;
  source_language: string;
  target_language: string;
  source_preview: string;
  translated_preview: string;
  provider: string;
  created_at: string;
};

function languageName(code: string) {
  const language = languageOptions.find((item) => item.code === code);
  return language ? `${language.native} · ${language.name}` : code.toUpperCase();
}

export default function HistoryPage() {
  const [items, setItems] = useState<DocumentRecord[]>([]);
  const [translations, setTranslations] = useState<TranslationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [docs, translated] = await Promise.all([
        api<DocumentRecord[]>("/documents?limit=100"),
        api<TranslationRecord[]>("/ai/translations?limit=100"),
      ]);
      setItems(docs);
      setTranslations(translated);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load your history");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function remove(id: string) {
    if (!window.confirm("Delete this document, its OCR text and linked translations? This cannot be undone.")) return;
    try {
      await api<void>(`/documents/${id}`, { method: "DELETE" });
      setItems((rows) => rows.filter((item) => item.id !== id));
      setTranslations((rows) => rows.filter((item) => item.document_id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete document");
    }
  }

  return <>
    <PageTitle eyebrow="YOUR READING DESK" title="Translation history." subtitle="Your private uploads and the translations you have created." action={<button className="btn btn-secondary" onClick={() => void load()}><RefreshCw size={14} /> Refresh</button>} />
    {error && <div className="alert alert-danger" role="alert" style={{ marginBottom: 13 }}>{error}</div>}

    <section className="card history-list">
      <div className="section-head" style={{ padding: 17, marginBottom: 0 }}>
        <div><h2>Translations</h2><p>Saved source and translated text, linked to the original document when available.</p></div>
        <StatusPill tone="info">{translations.length} saved</StatusPill>
      </div>
      {loading ? <p className="field-help" style={{ padding: 17 }}>Loading translations…</p> : translations.length === 0 ? <div style={{ padding: 17 }}><EmptyState title="No translations yet" detail="When you translate reviewed text, it will be saved here." action={<Link href="/reader" className="btn btn-primary">Open reader</Link>} /></div> : translations.map((item) => <article className="history-row" key={item.id} style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr) auto" }}>
        <div style={{ minWidth: 0 }}><div style={{ display: "flex", alignItems: "center", gap: 7 }}><Languages size={14} /><strong>{languageName(item.source_language)}</strong></div><p style={{ margin: "6px 0 0", color: "var(--muted)", fontSize: 11, lineHeight: 1.6 }}>{item.source_preview}{item.source_preview.length >= 180 ? "…" : ""}</p></div>
        <div style={{ minWidth: 0 }}><strong>{languageName(item.target_language)}</strong><p style={{ margin: "6px 0 0", fontSize: 11, lineHeight: 1.6 }}>{item.translated_preview}{item.translated_preview.length >= 180 ? "…" : ""}</p></div>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 7 }}><small>{new Date(item.created_at).toLocaleDateString()}</small>{item.document_id ? <Link className="text-link" href={`/reader?document=${item.document_id}`}>Open <ArrowRight size={12} /></Link> : <StatusPill>Text only</StatusPill>}</div>
      </article>)}
    </section>

    <section className="card history-list" style={{ marginTop: 16 }}>
      <div className="section-head" style={{ padding: 17, marginBottom: 0 }}>
        <div><h2>Uploaded newspapers</h2><p>Private files and OCR processing status.</p></div>
        <StatusPill>{items.length} documents</StatusPill>
      </div>
      {items.length > 0 && <div className="history-head"><span>Document</span><span>Uploaded</span><span>Processing</span><span>Actions</span></div>}
      {loading ? <div style={{ padding: 20, fontSize: 11, color: "var(--muted)" }}>Loading your documents…</div> : items.length === 0 ? <div style={{ padding: 16 }}><EmptyState title="Nothing in your uploads yet" detail="Your newspapers will appear here after you scan or upload a page." action={<Link href="/scan" className="btn btn-primary">Upload a newspaper</Link>} /></div> : items.map((item) => <div className="history-row" key={item.id}>
        <div style={{ display: "flex", alignItems: "center", gap: 9, minWidth: 0 }}><span className="file-icon"><FileText size={15} /></span><div style={{ minWidth: 0 }}><strong style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", display: "block" }}>{item.original_filename}</strong><small>{(item.size_bytes / 1024 / 1024).toFixed(2)} MB</small></div></div>
        <span>{new Date(item.created_at).toLocaleDateString()}</span>
        <span><StatusPill tone={item.status === "completed" ? "success" : item.status === "failed" ? "danger" : "warning"}>{item.status}</StatusPill></span>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>{item.status === "completed" && <Link className="text-link" href={`/reader?document=${item.id}`}>Read</Link>}<button className="icon-button" style={{ width: 27, height: 27 }} title="Delete document" aria-label={`Delete ${item.original_filename}`} onClick={() => void remove(item.id)}><Trash2 size={13} /></button></div>
      </div>)}
    </section>
  </>;
}
