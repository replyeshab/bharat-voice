"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  BookOpenText,
  Brain,
  CheckCircle2,
  FileScan,
  Languages,
  Sparkles,
  Video,
} from "lucide-react";
import { PageTitle, StatusPill, EmptyState } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";

const actions = [
  { href: "/scan", title: "Upload notes & PDFs", detail: "Bring textbook chapters, class notes, assignments and scanned pages into your study library.", icon: FileScan, number: "01" },
  { href: "/learn", title: "Study with AI", detail: "Generate structured notes, ask questions, translate material and understand difficult concepts.", icon: Brain, number: "02" },
  { href: "/settings", title: "Watch in your language", detail: "Connect the BharatVoice Chrome extension for translated voice-over on supported video tabs.", icon: Video, number: "03" },
];

export default function DashboardPage() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [languageCount, setLanguageCount] = useState<number | null>(null);

  useEffect(() => {
    api<DocumentRecord[]>("/documents?limit=4").then(setDocuments).catch(() => setDocuments([])).finally(() => setLoading(false));
    api<{ languages: unknown[] }>("/languages").then((result) => setLanguageCount(result.languages.length)).catch(() => setLanguageCount(null));
  }, []);

  const completed = documents.filter((item) => item.status === "completed").length;

  return <>
    <PageTitle eyebrow="YOUR STUDY WORKSPACE" title="Learn in the language you think in." subtitle="Bring your notes, textbooks and lectures together. Understand the material, not just the words." action={<Link href="/scan" className="btn btn-primary"><FileScan size={15} /> Upload notes</Link>} />

    <motion.section className="hero-panel product-dashboard-hero" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
      <div className="hero-copy">
        <div className="hero-kicker"><span /> A STUDY SPACE THAT SPEAKS YOUR LANGUAGE</div>
        <h2>From a difficult page to a concept you understand.</h2>
        <p>Upload class notes or a PDF. Generate clear study summaries, ask grounded questions with page references, translate technical material and explore video lessons in your preferred language.</p>
        <div className="dashboard-hero-actions">
          <Link href="/learn" className="btn"><BookOpenText size={15} /> Open study workspace <ArrowRight size={14} /></Link>
          <Link href="/scan" className="hero-secondary-link">Add learning material <ArrowRight size={14} /></Link>
        </div>
      </div>
      <div className="hero-art product-hero-art" aria-hidden="true">
        <span className="hero-coordinate">BHARAT · MANY LANGUAGES</span>
        <motion.div className="hero-globe product-hero-orb" animate={{ y: [0, -10, 0], rotate: [0, 5, 0] }} transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}>
          <Brain size={45} strokeWidth={1.25} />
        </motion.div>
        <span className="hero-orbit hero-orbit--one" /><span className="hero-orbit hero-orbit--two" />
      </div>
    </motion.section>

    <section className="metrics-row product-metrics" aria-label="Your study library">
      <div className="card metric-card"><div className="metric-icon"><FileScan size={18} /></div><div><div className="metric-value">{documents.length}</div><div className="metric-label">Recent materials</div></div></div>
      <div className="card metric-card"><div className="metric-icon"><CheckCircle2 size={18} /></div><div><div className="metric-value">{completed}</div><div className="metric-label">Ready to study</div></div></div>
      <div className="card metric-card"><div className="metric-icon"><Languages size={18} /></div><div><div className="metric-value">{languageCount ?? "—"}</div><div className="metric-label">Languages in registry</div></div></div>
    </section>

    <section className="dashboard-product-actions">
      <div className="section-head"><div><h2>What do you want to do today?</h2><p>One learning workspace for documents, explanations and translated lectures.</p></div><StatusPill tone="info">Student workspace</StatusPill></div>
      <div className="product-action-grid">
        {actions.map(({ href, title, detail, icon: Icon, number }, index) => (
          <motion.div key={href} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, delay: index * 0.06 }}>
            <Link href={href} className="card product-action-card">
              <div className="product-action-top"><span>{number}</span><span className="product-action-icon"><Icon size={19} /></span></div>
              <strong>{title}</strong><p>{detail}</p><span className="product-action-link">Open <ArrowRight size={14} /></span>
            </Link>
          </motion.div>
        ))}
      </div>
    </section>

    <div className="dashboard-lower-grid">
      <section className="dashboard-sample-panel">
        <div className="section-head"><div><h2>Your material becomes a learning companion</h2><p>Keep the source, context and explanation connected.</p></div></div>
        <div className="story-list">
          <article className="card story-card"><span className="story-rule" /><div><div className="story-meta">UNDERSTAND</div><h3>Summaries that preserve the important details.</h3><p>Move from a quick overview to structured concepts, formulas, worked examples and exam revision.</p></div><Sparkles className="story-arrow" size={17} /></article>
          <article className="card story-card"><span className="story-rule" /><div><div className="story-meta">ASK & EXPLORE</div><h3>Ask why, how and what happens next.</h3><p>Get answers grounded in selected pages, with source references and an honest response when evidence is missing.</p></div><BookOpenText className="story-arrow" size={17} /></article>
        </div>
      </section>
      <section className="card recent-panel product-recent-panel">
        <div className="section-head"><div><h2>Recent materials</h2><p>Your latest notes and PDF uploads.</p></div><Link className="text-link" href="/history">View library →</Link></div>
        {loading ? <p className="field-help">Loading your materials…</p> : documents.length ? documents.map((doc) => <div className="recent-row" key={doc.id}><div className="recent-file"><span className="file-icon"><FileScan size={16} /></span><div><strong>{doc.original_filename}</strong><small>{new Date(doc.created_at).toLocaleString()} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</small></div></div><StatusPill tone={doc.status === "completed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</StatusPill></div>) : <EmptyState title="Your study library is empty" detail="Upload lecture notes, textbook pages or a PDF to get started." action={<Link href="/scan" className="btn btn-primary">Upload your first notes <ArrowRight size={13} /></Link>} />}
      </section>
    </div>
  </>;
}
