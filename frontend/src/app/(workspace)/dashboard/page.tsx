"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  BookOpenText,
  CheckCircle2,
  FileScan,
  FileText,
  Languages,
  MessageCircleQuestion,
  PlayCircle,
} from "lucide-react";
import { PageTitle, StatusPill, EmptyState } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";

const features = [
  {
    href: "/scan",
    title: "Notes & PDFs",
    detail: "Upload class notes, textbook chapters and scanned pages.",
    action: "Add material",
    icon: FileScan,
    number: "01",
  },
  {
    href: "/summaries",
    title: "Study summaries",
    detail: "Create quick revision, detailed and exam-focused notes.",
    action: "Create notes",
    icon: BookOpenText,
    number: "02",
  },
  {
    href: "/ask",
    title: "Ask your materials",
    detail: "Get explanations grounded in your selected documents.",
    action: "Ask a question",
    icon: MessageCircleQuestion,
    number: "03",
  },
  {
    href: "/translate",
    title: "Translate",
    detail: "Read extracted learning material in your preferred language.",
    action: "Translate notes",
    icon: Languages,
    number: "04",
  },
  {
    href: "/video",
    title: "Video learning",
    detail: "Dub an uploaded lecture or configure experimental live voice-over.",
    action: "Explore video tools",
    icon: PlayCircle,
    number: "05",
  },
];

export default function DashboardPage() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [languageCount, setLanguageCount] = useState<number | null>(null);

  useEffect(() => {
    api<DocumentRecord[]>("/documents?limit=4")
      .then(setDocuments)
      .catch(() => setDocuments([]))
      .finally(() => setLoading(false));
    api<{ languages: unknown[] }>("/languages")
      .then((result) => setLanguageCount(result.languages.length))
      .catch(() => setLanguageCount(null));
  }, []);

  const completed = documents.filter((item) => item.status === "completed").length;

  return (
    <>
      <PageTitle
        eyebrow="YOUR STUDY SPACE"
        title="What would you like to learn today?"
        subtitle="Your notes, explanations, translations and video lessons — each in its own focused workspace."
        action={<Link href="/scan" className="btn btn-primary"><FileScan size={15} /> Upload notes</Link>}
      />

      <section className="mb-7 rounded-2xl border border-slate-200 bg-white px-5 py-6 shadow-sm sm:px-7 sm:py-8">
        <div className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-rose-600">BHARATVOICE · LEARN IN YOUR LANGUAGE</p>
          <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">One place for every step of studying.</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Start with your own learning material. Then choose exactly what you need — a summary, a clear explanation, a translation or help with a video lesson.</p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link href="/scan" className="inline-flex items-center gap-2 rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800">Add your notes <ArrowRight size={14} /></Link>
            <Link href="/history" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50">Open my library</Link>
          </div>
        </div>
      </section>

      <section className="mb-8 grid grid-cols-1 gap-3 sm:grid-cols-3" aria-label="Study workspace overview">
        <div className="card metric-card"><div className="metric-icon"><FileText size={18} /></div><div><div className="metric-value">{documents.length}</div><div className="metric-label">Recent materials</div></div></div>
        <div className="card metric-card"><div className="metric-icon"><CheckCircle2 size={18} /></div><div><div className="metric-value">{completed}</div><div className="metric-label">Ready to study</div></div></div>
        <div className="card metric-card"><div className="metric-icon"><Languages size={18} /></div><div><div className="metric-value">{languageCount ?? "—"}</div><div className="metric-label">Languages supported in registry</div></div></div>
      </section>

      <section className="mb-8">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div><h2 className="text-xl font-semibold tracking-tight text-slate-950">Learning tools</h2><p className="mt-1 text-sm text-slate-500">Choose one task at a time. Your workspace stays focused on that feature.</p></div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {features.map(({ href, title, detail, action, icon: Icon, number }, index) => (
            <motion.div key={href} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25, delay: index * 0.04 }}>
              <Link href={href} className="group flex h-full min-h-[190px] flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-rose-200 hover:shadow-md">
                <div className="flex items-center justify-between"><span className="text-xs font-semibold tracking-widest text-slate-400">{number}</span><span className="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-700"><Icon size={19} /></span></div>
                <h3 className="mt-5 text-base font-semibold text-slate-900">{title}</h3>
                <p className="mt-1 text-sm leading-5 text-slate-500">{detail}</p>
                <span className="mt-auto inline-flex items-center gap-1 pt-4 text-sm font-semibold text-rose-700">{action}<ArrowRight className="transition group-hover:translate-x-1" size={14} /></span>
              </Link>
            </motion.div>
          ))}
        </div>
      </section>

      <section className="card overflow-hidden">
        <div className="section-head"><div><h2>Recently added</h2><p>Your latest notes and PDFs.</p></div><Link className="text-link" href="/history">View full library <ArrowRight className="ml-1 inline" size={13} /></Link></div>
        {loading ? <p className="field-help">Loading your materials…</p> : documents.length ? documents.map((doc) => (
          <div className="recent-row" key={doc.id}>
            <div className="recent-file"><span className="file-icon"><FileScan size={16} /></span><div><strong>{doc.original_filename}</strong><small>{new Date(doc.created_at).toLocaleString()} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</small></div></div>
            <div className="flex items-center gap-3"><StatusPill tone={doc.status === "completed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</StatusPill>{doc.status === "completed" && <Link className="text-link" href={`/summaries?document=${doc.id}`}>Study <ArrowRight className="ml-1 inline" size={12} /></Link>}</div>
          </div>
        )) : (
          <div className="p-5"><EmptyState title="Your study library is empty" detail="Upload lecture notes, textbook pages or a PDF to get started." action={<Link href="/scan" className="btn btn-primary">Upload your first notes <ArrowRight size={13} /></Link>} /></div>
        )}
      </section>
    </>
  );
}
