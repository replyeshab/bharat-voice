"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { motion, useReducedMotion, useScroll, useSpring, useTransform } from "framer-motion";
import {
  ArrowRight, ArrowUpRight, BookOpenText, CheckCircle2, FileScan, FileText,
  Languages, MessageCircleQuestion, Sparkles, Clock3, Globe2
} from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { api, type DocumentRecord } from "@/lib/api";

const tools = [
  { href: "/scan", number: "01", title: "Bring your edition", detail: "Upload a newspaper PDF and turn its pages into searchable, structured content.", action: "Upload a newspaper", icon: FileScan, tone: "coral" },
  { href: "/summaries", number: "02", title: "Find the signal", detail: "Create a quick digest or move through verified, article-wise key points.", action: "Explore summaries", icon: BookOpenText, tone: "lavender" },
  { href: "/translate", number: "03", title: "Make it yours", detail: "Read stories in a language that feels natural. Translation status stays visible.", action: "Explore languages", icon: Languages, tone: "mint" },
  { href: "/ask", number: "04", title: "Go beyond the headline", detail: "Ask questions about your uploaded edition and trace answers back to pages.", action: "Ask BharatVoice", icon: MessageCircleQuestion, tone: "gold" },
];

const reveal = {
  hidden: { opacity: 0, y: 22, filter: "blur(5px)" },
  visible: { opacity: 1, y: 0, filter: "blur(0px)" },
};

export default function DashboardPage() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [languageCount, setLanguageCount] = useState<number | null>(null);
  const heroRef = useRef<HTMLElement>(null);
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: heroRef, offset: ["start start", "end start"] });
  const rawParallax = useTransform(scrollYProgress, [0, 1], [0, 64]);
  const parallaxY = useSpring(rawParallax, { stiffness: 90, damping: 24, mass: 0.4 });
  const heroOpacity = useTransform(scrollYProgress, [0, 0.85], [1, 0.78]);

  useEffect(() => {
    let active = true;
    api<DocumentRecord[]>("/documents?limit=4").then((items) => { if (active) setDocuments(items); }).catch(() => { if (active) setDocuments([]); }).finally(() => { if (active) setLoading(false); });
    api<{ languages: unknown[] }>("/languages").then((result) => { if (active) setLanguageCount(result.languages.length); }).catch(() => { if (active) setLanguageCount(null); });
    return () => { active = false; };
  }, []);

  const completed = documents.filter((item) => item.status === "completed").length;
  const motionSafe = reduceMotion ? { duration: 0 } : { duration: 0.62, ease: [0.22, 1, 0.36, 1] as const };

  return (
    <div className="editorial-dashboard">
      <motion.div initial={reduceMotion ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={motionSafe}>
        <PageTitle eyebrow="YOUR NEWS DESK" title="A clearer view of the world." subtitle="Your newspaper, thoughtfully organised. Read the stories, understand the context, and access them in your language." action={<Link href="/scan" className="btn btn-primary"><FileScan size={15} /> Add newspaper</Link>} />
      </motion.div>

      <motion.section ref={heroRef} className="ed-hero" style={reduceMotion ? undefined : { opacity: heroOpacity }} initial={reduceMotion ? false : { opacity: 0, y: 24, scale: 0.985 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ ...motionSafe, delay: 0.08 }}>
        <div className="ed-hero-grain" aria-hidden="true" />
        <motion.div className="ed-hero-orb ed-hero-orb--one" aria-hidden="true" animate={reduceMotion ? undefined : { x: [0, 18, 0], y: [0, -14, 0], scale: [1, 1.06, 1] }} transition={{ duration: 13, repeat: Infinity, ease: "easeInOut" }} />
        <motion.div className="ed-hero-orb ed-hero-orb--two" aria-hidden="true" animate={reduceMotion ? undefined : { x: [0, -14, 0], y: [0, 12, 0] }} transition={{ duration: 16, repeat: Infinity, ease: "easeInOut" }} />
        <div className="ed-hero-copy">
          <motion.span className="ed-overline" initial={reduceMotion ? false : { opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ ...motionSafe, delay: 0.2 }}><span className="ed-live-dot" /> THE BHARATVOICE READING ROOM</motion.span>
          <h2>News should feel<br /><em>closer to home.</em></h2>
          <p>Bring in a newspaper. We’ll help you separate editorial stories from noise, build a grounded digest, and make the reading experience more accessible.</p>
          <div className="ed-hero-actions">
            <Link href="/scan" className="ed-primary-link">Start with a newspaper <ArrowUpRight size={16} /></Link>
            <Link href="/history" className="ed-secondary-link">Browse your library <ArrowRight size={15} /></Link>
          </div>
        </div>
        <motion.div className="ed-hero-art" aria-hidden="true" style={reduceMotion ? undefined : { y: parallaxY }} whileHover={reduceMotion ? undefined : { rotate: -1.5, scale: 1.025 }} transition={{ type: "spring", stiffness: 180, damping: 18 }}>
          <div className="ed-paper-shadow" />
          <motion.div className="ed-paper" animate={reduceMotion ? undefined : { rotate: [5, 3.5, 5], y: [0, -7, 0] }} transition={{ duration: 8, repeat: Infinity, ease: "easeInOut" }}>
            <div className="ed-paper-masthead">THE DAILY EDITION <span>VOL. 01 · INDIA</span></div>
            <div className="ed-paper-rule" />
            <div className="ed-paper-kicker">A NEW WAY TO READ</div>
            <div className="ed-paper-headline">The world,<br />in your words.</div>
            <div className="ed-paper-columns"><i /><i /><i /><i /><i /><i /><i /><i /></div>
            <div className="ed-paper-stamp"><Globe2 size={16} /><span>READ<br />EVERYWHERE</span></div>
          </motion.div>
          <motion.div className="ed-floating-note" animate={reduceMotion ? undefined : { y: [0, -6, 0] }} transition={{ duration: 4.5, repeat: Infinity, ease: "easeInOut" }}><Languages size={15} /><span>বাংলা · हिन्दी · தமிழ்</span></motion.div>
        </motion.div>
        <div className="ed-hero-footer"><span>READ WITH CONTEXT</span><span>ACCESS WITHOUT BARRIERS</span><span>BUILT FOR MANY VOICES</span></div>
      </motion.section>

      <motion.section className="ed-stats" aria-label="Your reading overview" variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.09 } } }} initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.2 }}>
        <motion.div className="ed-stat" variants={reveal} transition={motionSafe}><span className="ed-stat-icon"><FileText size={17} /></span><div><strong>{documents.length}</strong><span>Recent editions</span></div><small>IN YOUR LIBRARY</small></motion.div>
        <motion.div className="ed-stat" variants={reveal} transition={motionSafe}><span className="ed-stat-icon ed-stat-icon--green"><CheckCircle2 size={17} /></span><div><strong>{completed}</strong><span>Ready to explore</span></div><small>PROCESSED</small></motion.div>
        <motion.div className="ed-stat" variants={reveal} transition={motionSafe}><span className="ed-stat-icon ed-stat-icon--violet"><Languages size={17} /></span><div><strong>{languageCount ?? "—"}</strong><span>Languages in registry</span></div><small>FEATURE SUPPORT VARIES</small></motion.div>
      </motion.section>

      <section className="ed-tools-section">
        <motion.div className="ed-section-heading" variants={reveal} initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.35 }} transition={motionSafe}><div><span className="ed-section-kicker">THE READING FLOW</span><h2>From page to perspective.</h2></div><span className="ed-section-aside">FOUR SIMPLE STEPS <ArrowRight size={13} /></span></motion.div>
        <div className="ed-tools-grid">
          {tools.map(({ href, number, title, detail, action, icon: Icon, tone }, index) => (
            <motion.div key={href} className="ed-tool-motion" variants={reveal} initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.18 }} transition={{ ...motionSafe, delay: reduceMotion ? 0 : index * 0.08 }} whileHover={reduceMotion ? undefined : { y: -8, rotateX: 2, rotateY: -1, transition: { type: "spring", stiffness: 260, damping: 18 } }}>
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
        <motion.div className="ed-section-heading" variants={reveal} initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.35 }} transition={motionSafe}><div><span className="ed-section-kicker">PICK UP WHERE YOU LEFT OFF</span><h2>Your latest editions.</h2></div><Link href="/history" className="ed-view-all">View library <ArrowRight size={14} /></Link></motion.div>
        <motion.div className="ed-recent-panel" initial={reduceMotion ? false : { opacity: 0, y: 18 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.15 }} transition={motionSafe}>
          {loading ? <div className="ed-loading"><span /> Gathering your editions…</div> : documents.length ? documents.map((doc, index) => (
            <motion.div className="ed-recent-row" key={doc.id} initial={reduceMotion ? false : { opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ ...motionSafe, delay: reduceMotion ? 0 : index * 0.055 }}>
              <span className="ed-recent-index">0{index + 1}</span>
              <span className="ed-recent-file"><FileScan size={18} /></span>
              <div className="ed-recent-info"><strong>{doc.original_filename}</strong><small><Clock3 size={11} /> {new Date(doc.created_at).toLocaleString()} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</small></div>
              <StatusPill tone={doc.status === "completed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</StatusPill>
              {doc.status === "completed" ? <Link href={`/summaries?document=${doc.id}`} className="ed-row-action" aria-label={`Read summary for ${doc.original_filename}`}><ArrowUpRight size={17} /></Link> : <span className="ed-row-action ed-row-action--muted"><ArrowRight size={16} /></span>}
            </motion.div>
          )) : <div className="ed-empty"><div className="ed-empty-mark"><Sparkles size={20} /></div><div><strong>Your reading room is waiting.</strong><p>Add your first newspaper edition to create a grounded digest and start exploring.</p></div><Link href="/scan" className="ed-primary-link">Upload first edition <ArrowRight size={15} /></Link></div>}
        </motion.div>
      </section>

      <motion.div className="ed-trust-note" initial={reduceMotion ? false : { opacity: 0, y: 12 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={motionSafe}><span><CheckCircle2 size={15} /> SOURCE-AWARE BY DESIGN</span><p>Summaries are built from verified editorial text where available. Translation can vary by language, and uncertain content should always be checked against the original page.</p></motion.div>
    </div>
  );
}
