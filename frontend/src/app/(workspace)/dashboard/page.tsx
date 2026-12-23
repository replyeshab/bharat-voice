"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight, ArrowUpRight, BookOpenText, CheckCircle2, FileScan, FileText,
  Languages, MessageCircleQuestion, Sparkles, Clock3, Globe2
} from "lucide-react";
import { PageTitle, StatusPill, EmptyState } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";

const tools = [
  { href: "/scan", number: "01", title: "Bring your edition", detail: "Upload a newspaper PDF and turn its pages into searchable, structured content.", action: "Upload a newspaper", icon: FileScan, tone: "coral" },
  { href: "/summaries", number: "02", title: "Find the signal", detail: "Create a quick digest or move through verified, article-wise key points.", action: "Explore summaries", icon: BookOpenText, tone: "lavender" },
  { href: "/translate", number: "03", title: "Make it yours", detail: "Read stories in a language that feels natural. Translation status stays visible.", action: "Explore languages", icon: Languages, tone: "mint" },
  { href: "/ask", number: "04", title: "Go beyond the headline", detail: "Ask questions about your uploaded edition and trace answers back to pages.", action: "Ask BharatVoice", icon: MessageCircleQuestion, tone: "gold" },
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

  return (
    <div className="editorial-dashboard">
      <PageTitle eyebrow="YOUR NEWS DESK" title="A clearer view of the world." subtitle="Your newspaper, thoughtfully organised. Read the stories, understand the context, and access them in your language." action={<Link href="/scan" className="btn btn-primary"><FileScan size={15} /> Add newspaper</Link>} />

      <section className="ed-hero">
        <div className="ed-hero-grain" aria-hidden="true" />
        <div className="ed-hero-copy">
          <span className="ed-overline"><span className="ed-live-dot" /> THE BHARATVOICE READING ROOM</span>
          <h2>News should feel<br /><em>closer to home.</em></h2>
          <p>Bring in a newspaper. We’ll help you separate editorial stories from noise, build a grounded digest, and make the reading experience more accessible.</p>
          <div className="ed-hero-actions">
            <Link href="/scan" className="ed-primary-link">Start with a newspaper <ArrowUpRight size={16} /></Link>
            <Link href="/history" className="ed-secondary-link">Browse your library <ArrowRight size={15} /></Link>
          </div>
        </div>
        <div className="ed-hero-art" aria-hidden="true">
          <div className="ed-paper-shadow" />
          <div className="ed-paper">
            <div className="ed-paper-masthead">THE DAILY EDITION <span>VOL. 01 · INDIA</span></div>
            <div className="ed-paper-rule" />
            <div className="ed-paper-kicker">A NEW WAY TO READ</div>
            <div className="ed-paper-headline">The world,<br />in your words.</div>
            <div className="ed-paper-columns"><i /><i /><i /><i /><i /><i /><i /><i /></div>
            <div className="ed-paper-stamp"><Globe2 size={16} /><span>READ<br />EVERYWHERE</span></div>
          </div>
          <div className="ed-floating-note"><Languages size={15} /><span>বাংলা · हिन्दी · தமிழ்</span></div>
        </div>
        <div className="ed-hero-footer"><span>READ WITH CONTEXT</span><span>ACCESS WITHOUT BARRIERS</span><span>BUILT FOR MANY VOICES</span></div>
      </section>

      <section className="ed-stats" aria-label="Your reading overview">
        <div className="ed-stat"><span className="ed-stat-icon"><FileText size={17} /></span><div><strong>{documents.length}</strong><span>Recent editions</span></div><small>IN YOUR LIBRARY</small></div>
        <div className="ed-stat"><span className="ed-stat-icon ed-stat-icon--green"><CheckCircle2 size={17} /></span><div><strong>{completed}</strong><span>Ready to explore</span></div><small>PROCESSED</small></div>
        <div className="ed-stat"><span className="ed-stat-icon ed-stat-icon--violet"><Languages size={17} /></span><div><strong>{languageCount ?? "—"}</strong><span>Languages in registry</span></div><small>FEATURE SUPPORT VARIES</small></div>
      </section>

      <section className="ed-tools-section">
        <div className="ed-section-heading"><div><span className="ed-section-kicker">THE READING FLOW</span><h2>From page to perspective.</h2></div><span className="ed-section-aside">FOUR SIMPLE STEPS <ArrowRight size={13} /></span></div>
        <div className="ed-tools-grid">
          {tools.map(({ href, number, title, detail, action, icon: Icon, tone }, index) => (
            <motion.div key={href} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, delay: index * 0.06 }}>
              <Link href={href} className="ed-tool-card">
                <div className="ed-tool-top"><span>{number} / 04</span><span className={"ed-tool-icon ed-tool-icon--" + tone}><Icon size={19} /></span></div>
                <h3>{title}</h3><p>{detail}</p>
                <span className="ed-tool-action">{action}<ArrowUpRight size={15} /></span>
              </Link>
            </motion.div>
          ))}
        </div>
      </section>

      <section className="ed-library-section">
        <div className="ed-section-heading"><div><span className="ed-section-kicker">PICK UP WHERE YOU LEFT OFF</span><h2>Your latest editions.</h2></div><Link href="/history" className="ed-view-all">View library <ArrowRight size={14} /></Link></div>
        <div className="ed-recent-panel">
          {loading ? <div className="ed-loading"><span /> Gathering your editions…</div> : documents.length ? documents.map((doc, index) => (
            <div className="ed-recent-row" key={doc.id}>
              <span className="ed-recent-index">0{index + 1}</span>
              <span className="ed-recent-file"><FileScan size={18} /></span>
              <div className="ed-recent-info"><strong>{doc.original_filename}</strong><small><Clock3 size={11} /> {new Date(doc.created_at).toLocaleString()} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</small></div>
              <StatusPill tone={doc.status === "completed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</StatusPill>
              {doc.status === "completed" ? <Link href={`/summaries?document=${doc.id}`} className="ed-row-action" aria-label={`Read summary for ${doc.original_filename}`}><ArrowUpRight size={17} /></Link> : <span className="ed-row-action ed-row-action--muted"><ArrowRight size={16} /></span>}
            </div>
          )) : <div className="ed-empty"><div className="ed-empty-mark"><Sparkles size={20} /></div><div><strong>Your reading room is waiting.</strong><p>Add your first newspaper edition to create a grounded digest and start exploring.</p></div><Link href="/scan" className="ed-primary-link">Upload first edition <ArrowRight size={15} /></Link></div>}
        </div>
      </section>

      <div className="ed-trust-note"><span><CheckCircle2 size={15} /> SOURCE-AWARE BY DESIGN</span><p>Summaries are built from verified editorial text where available. Translation can vary by language, and uncertain content should always be checked against the original page.</p></div>
    </div>
  );
}
