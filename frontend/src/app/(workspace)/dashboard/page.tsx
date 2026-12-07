"use client";
import Link from "next/link";
import { ArrowRight, AudioLines, BookOpenText, FileScan, Globe2, Info, Languages, MessageCircle, Volume2 } from "lucide-react";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { PageTitle, StatusPill, EmptyState } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";

const actions = [
  { href: "/scan", title: "Scan an edition", detail: "Upload newspaper pages or a multi-page PDF", icon: FileScan, number: "01" },
  { href: "/qa", title: "Ask your newspaper", detail: "Chat with up to five selected documents", icon: MessageCircle, number: "02" },
  { href: "/voice-chat", title: "Start voice chat", detail: "Speak naturally and hear grounded answers", icon: AudioLines, number: "03" },
  { href: "/reader", title: "Read in your language", detail: "Explore extracted stories and translations", icon: BookOpenText, number: "04" },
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
    <PageTitle eyebrow="YOUR PERSONAL NEWS DESK" title="Welcome back." subtitle="Your newspapers, languages and conversations—together in one place." action={<Link href="/scan" className="btn btn-primary"><FileScan size={15} /> New upload</Link>} />
    <motion.section className="hero-panel product-dashboard-hero" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}>
      <div className="hero-copy">
        <div className="hero-kicker"><span /> A READING DESK THAT SPEAKS YOUR LANGUAGE</div>
        <h2>Local stories. Clear context. Your language.</h2>
        <p>Bring a newspaper into Bharat Voice. Scan it, explore the stories, ask questions across pages and listen to answers when reading isn’t convenient.</p>
        <div className="dashboard-hero-actions">
          <Link href="/scan" className="btn"><FileScan size={15} /> Start with a newspaper <ArrowRight size={14} /></Link>
          <Link href="/qa" className="hero-secondary-link">Explore document Q&A <ArrowRight size={14} /></Link>
        </div>
      </div>
      <div className="hero-art product-hero-art" aria-hidden="true">
        <span className="hero-coordinate">BHARAT · MANY VOICES</span>
        <motion.div className="hero-globe product-hero-orb" animate={{ y: [0, -10, 0], rotate: [0, 5, 0] }} transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}><AudioLines size={45} strokeWidth={1.25} /></motion.div>
        <span className="hero-orbit hero-orbit--one" /><span className="hero-orbit hero-orbit--two" />
      </div>
    </motion.section>

    <section className="metrics-row product-metrics" aria-label="Your workspace activity">
      <div className="card metric-card"><div className="metric-icon"><FileScan size={18} /></div><div><div className="metric-value">{documents.length}</div><div className="metric-label">Recent uploads</div></div></div>
      <div className="card metric-card"><div className="metric-icon"><CheckCircleIcon /></div><div><div className="metric-value">{completed}</div><div className="metric-label">Ready to explore</div></div></div>
      <div className="card metric-card"><div className="metric-icon"><Languages size={18} /></div><div><div className="metric-value">{languageCount ?? "—"}</div><div className="metric-label">Languages in registry</div></div></div>
    </section>

    <section className="dashboard-product-actions">
      <div className="section-head"><div><h2>What would you like to do?</h2><p>Choose a workflow. Bharat Voice takes care of the steps in between.</p></div><StatusPill tone="info">Your workspace</StatusPill></div>
      <div className="product-action-grid">
        {actions.map(({ href, title, detail, icon: Icon, number }, index) => (
          <motion.div key={href} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, delay: index * 0.06 }}>
            <Link href={href} className="card product-action-card">
              <div className="product-action-top"><span>{number}</span><span className="product-action-icon"><Icon size={19} /></span></div>
              <strong>{title}</strong><p>{detail}</p><span className="product-action-link">Open workflow <ArrowRight size={14} /></span>
            </Link>
          </motion.div>
        ))}
      </div>
    </section>

    <div className="dashboard-lower-grid">
      <section className="dashboard-sample-panel">
        <div className="section-head"><div><h2>A newspaper, made easier to follow</h2><p>See how Bharat Voice organises what it extracts.</p></div></div>
        <div className="story-list">
          <article className="card story-card"><span className="story-rule" /><div><div className="story-meta">SAMPLE COPY <span>·</span> COMMUNITY</div><h3>A neighbourhood market, told through its many voices.</h3><p>Illustrative editorial text for the reader preview. This is not a reported news story.</p></div><BookOpenText className="story-arrow" size={17} /></article>
          <article className="card story-card"><span className="story-rule" /><div><div className="story-meta">SAMPLE COPY <span>·</span> CULTURE</div><h3>Why the words we inherit deserve a place online.</h3><p>Explore language scripts and the different levels of feature support in the language library.</p></div><Globe2 className="story-arrow" size={17} /></article>
        </div>
        <p className="demo-caption"><Info size={13} /> These editorial cards are sample content, not real news.</p>
      </section>
      <section className="card recent-panel product-recent-panel">
        <div className="section-head"><div><h2>Recent documents</h2><p>Your latest newspaper uploads.</p></div><Link className="text-link" href="/history">View history →</Link></div>
        {loading ? <p className="field-help">Loading your documents…</p> : documents.length ? documents.map((doc) => <div className="recent-row" key={doc.id}><div className="recent-file"><span className="file-icon"><FileScan size={16} /></span><div><strong>{doc.original_filename}</strong><small>{new Date(doc.created_at).toLocaleString()} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</small></div></div><StatusPill tone={doc.status === "completed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</StatusPill></div>) : <EmptyState title="Your reading desk is clear" detail="Upload a newspaper image or PDF and it will appear here while OCR runs." action={<Link href="/scan" className="btn btn-primary">Upload your first page <ArrowRight size={13} /></Link>} />}
      </section>
    </div>
    <div className="dashboard-voice-footnote"><Volume2 size={15} /> Prefer listening? Your voice chat and speech-translation tools are separate, so each stays focused on its job.</div>
  </>;
}

function CheckCircleIcon() {
  return <span className="dashboard-check-icon">✓</span>;
}
