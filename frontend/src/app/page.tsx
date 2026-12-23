"use client";

import Link from "next/link";
import { motion, useReducedMotion, useScroll, useSpring } from "framer-motion";
import { useState } from "react";
import {
  ArrowDown, ArrowRight, AudioLines, BookOpenText, Check, ChevronDown,
  FileScan, Globe2, Languages, Mail, Menu, ShieldCheck, Sparkles,
  Volume2, X, ScanText, Newspaper, Quote,
} from "lucide-react";
import { LanguageSplash } from "@/components/language-splash";

const steps = [
  { number: "01", title: "Bring the edition", description: "Upload a newspaper PDF. BharatVoice reads its pages and identifies the structure of the edition.", icon: FileScan },
  { number: "02", title: "Find the story", description: "Explore a grounded newspaper digest and article-wise summaries, with source pages kept in view.", icon: BookOpenText },
  { number: "03", title: "Make it yours", description: "Translate supported stories, listen along and ask questions grounded in the uploaded edition.", icon: Volume2 },
];

const languages = ["বাংলা", "हिन्दी", "ଓଡ଼ିଆ", "অসমীয়া", "தமிழ்", "తెలుగు", "ಕನ್ನಡ", "മലയാളം", "ਪੰਜਾਬੀ", "اردو", "ᱥᱟᱱᱛᱟᱲ"];

const faqs = [
  { q: "What can I upload?", a: "BharatVoice is designed around newspaper PDF editions. Upload a PDF to begin extracting its pages, editorial content and article candidates." },
  { q: "Are summaries generated from the original newspaper?", a: "Yes. The digest and newspaper Q&A are designed to use extracted editorial content from the uploaded edition. Page references help readers return to the source." },
  { q: "Can I translate every newspaper into every language?", a: "Not yet. Support varies by language and by feature. The language library separates OCR, translation and speech availability so capabilities are not overstated." },
  { q: "Does BharatVoice read advertisements as news?", a: "The pipeline attempts to separate advertisements from editorial content and flags uncertain regions for review. Image-only ads and unusual layouts can still require human checking." },
  { q: "Can I listen instead of reading?", a: "Read-aloud is available for supported language and content combinations. Availability is shown in the workspace rather than assumed for every language." },
];

const sectionReveal = {
  hidden: { opacity: 1, y: 22 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.9, ease: [0.22, 1, 0.36, 1] as const } },
};

const demoCopy = [
  { label: "The edition", eyebrow: "SOURCE DOCUMENT", title: "One newspaper. A whole world of context.", body: "Start with the original pages. Keep the source close while you explore the stories, summaries and translations.", tag: "PAGE-AWARE READING", icon: Newspaper },
  { label: "The digest", eyebrow: "EDITORIAL DIGEST", title: "The important details, easier to follow.", body: "Move from a full edition to a concise digest and article-wise summaries without losing the thread of the original reporting.", tag: "SOURCE-GROUNDED SUMMARIES", icon: ScanText },
  { label: "Your language", eyebrow: "MULTILINGUAL ACCESS", title: "Read it. Hear it. Ask about it.", body: "Explore supported translations, listen to stories and ask questions whose answers stay grounded in the uploaded newspaper.", tag: "READ · LISTEN · EXPLORE", icon: Languages },
];

export default function LandingPage() {
  const reduceMotion = useReducedMotion();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [activeDemo, setActiveDemo] = useState(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const { scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 100, damping: 30, restDelta: 0.001 });
  const DemoIcon = demoCopy[activeDemo].icon;

  return (
    <div className="public-page public-page--cinematic">
      <motion.div className="landing-scroll-progress" style={{ scaleX: progress }} />
      <LanguageSplash autoDismiss />
      <header className={`cinematic-nav ${mobileNavOpen ? "cinematic-nav--open" : ""}`}>
        <Link href="/" className="cinematic-brand" aria-label="BharatVoice home">
          <span className="cinematic-brand-mark"><AudioLines size={21} strokeWidth={2.1} /></span>
          <span className="cinematic-brand-type">bharat<span>voice</span><small>NEWS. IN YOUR LANGUAGE.</small></span>
        </Link>
        <nav className="cinematic-nav-links" id="public-navigation" aria-label="Main navigation">
          <a href="#experience" onClick={() => setMobileNavOpen(false)}>Experience</a>
          <a href="#how-it-works" onClick={() => setMobileNavOpen(false)}>How it works</a>
          <a href="#languages" onClick={() => setMobileNavOpen(false)}>Languages</a>
          <a href="#faq" onClick={() => setMobileNavOpen(false)}>FAQ</a>
          <Link className="cinematic-nav-mobile-cta" href="/login" onClick={() => setMobileNavOpen(false)}>Enter workspace <ArrowRight size={15} /></Link>
        </nav>
        <Link className="cinematic-nav-cta" href="/login">Open BharatVoice <ArrowRight size={15} /></Link>
        <button type="button" className="cinematic-menu-toggle" aria-label={mobileNavOpen ? "Close navigation menu" : "Open navigation menu"} aria-expanded={mobileNavOpen} aria-controls="public-navigation" onClick={() => setMobileNavOpen((open) => !open)}>
          {mobileNavOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>

      <main>
        <section className="kinetic-hero" aria-labelledby="hero-title">
          <div className="kinetic-hero-copy">
            <motion.div initial={reduceMotion ? false : { opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .7 }}>
              <div className="kinetic-eyebrow"><span className="eyebrow-pulse" /> A NEW WAY TO EXPERIENCE THE NEWS</div>
              <h1 id="hero-title">The world is<br />in the news.<br /><em>Make it yours.</em></h1>
              <p>Newspapers carry the stories that shape us. BharatVoice helps you understand them, explore them in your language and listen without losing the original context.</p>
              <div className="kinetic-actions">
                <Link href="/login" className="kinetic-primary">Explore BharatVoice <ArrowRight size={16} /></Link>
                <a href="#experience" className="kinetic-secondary">Discover the experience <ArrowDown size={15} /></a>
              </div>
              <div className="kinetic-trust"><ShieldCheck size={15} /> Grounded in your uploaded edition <span /> Built for multilingual India</div>
            </motion.div>
            <div className="kinetic-hero-foot"><span>01 / THE READING EXPERIENCE</span><span>SCROLL TO EXPLORE ↓</span></div>
          </div>
          <div className="kinetic-hero-art" aria-label="Animated typography representing many languages">
            <div className="kinetic-art-grid" />
            <div className="type-orbit type-orbit-a"><span>BHARATVOICE · READ BEYOND LANGUAGE · </span></div>
            <div className="type-orbit type-orbit-b"><span>NEWS · CONTEXT · ACCESS · </span></div>
            <div className="type-orbit type-orbit-c"><span>বাংলা · हिन्दी · தமிழ் · తెలుగు · </span></div>
            <motion.div className="kinetic-art-core" animate={reduceMotion ? undefined : { rotate: 360 }} transition={{ duration: 70, repeat: Infinity, ease: "linear" }}>
              <div className="kinetic-core-inner"><AudioLines size={44} strokeWidth={1.15} /><span>ONE SHARED<br />STORY</span></div>
            </motion.div>
            <motion.div className="kinetic-floating-note kinetic-note-top" animate={reduceMotion ? undefined : { y: [0, -9, 0] }} transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}><Globe2 size={15} /> MANY LANGUAGES</motion.div>
            <motion.div className="kinetic-floating-note kinetic-note-bottom" animate={reduceMotion ? undefined : { y: [0, 8, 0] }} transition={{ duration: 7, repeat: Infinity, ease: "easeInOut" }}><Volume2 size={15} /> READ · LISTEN · ASK</motion.div>
            <div className="kinetic-art-index">BHARATVOICE / 001</div>
          </div>
        </section>

        <section className="statement-band">
          <div className="statement-label">THE REASON WE EXIST <span>✳</span></div>
          <h2>Language should open doors.<br /><em>Never close them.</em></h2>
          <p>We’re making newspaper reading more accessible—without losing the source, the nuance or the language that feels like home.</p>
        </section>

        <motion.section className="experience-section" id="experience" initial="hidden" whileInView="visible" viewport={{ once: true, amount: .04, margin: "0px 0px -8% 0px" }} variants={sectionReveal}>
          <div className="experience-heading">
            <div><span className="section-kicker">A CLOSER LOOK</span><h2>One edition.<br /><em>More ways in.</em></h2></div>
            <p>Move through the experience. Each step stays connected to the newspaper you uploaded.</p>
          </div>
          <div className="experience-console">
            <div className="experience-tabs" role="tablist" aria-label="BharatVoice experience">
              {demoCopy.map((item, index) => <button key={item.label} type="button" role="tab" aria-selected={activeDemo === index} className={activeDemo === index ? "experience-tab is-active" : "experience-tab"} onClick={() => setActiveDemo(index)}><span>0{index + 1}</span>{item.label}<ArrowRight size={14} /></button>)}
            </div>
            <motion.div className="experience-preview" key={activeDemo} initial={reduceMotion ? false : { opacity: 0, x: 18 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: .45 }}>
              <div className="preview-window-bar"><span /><span /><span /><small>BHARATVOICE / READER</small></div>
              <div className="preview-content">
                <div className="preview-paper">
                  <div className="preview-paper-masthead">THE DAILY EDITION <span>VOL. 01 · INDIA</span></div>
                  <div className="preview-paper-rule" />
                  <div className="preview-paper-kicker">TODAY’S STORIES</div>
                  <div className="preview-paper-headline">A wider view<br />of the world.</div>
                  <div className="preview-paper-columns"><i /><i /><i /><i /><i /><i /></div>
                  <div className="preview-paper-photo"><div /><span>YOUR EDITION, KEPT IN CONTEXT</span></div>
                </div>
                <div className="preview-explainer">
                  <span className="preview-eyebrow">{demoCopy[activeDemo].eyebrow}</span>
                  <div className="preview-icon"><DemoIcon size={22} /></div>
                  <h3>{demoCopy[activeDemo].title}</h3>
                  <p>{demoCopy[activeDemo].body}</p>
                  <div className="preview-tag"><Check size={13} /> {demoCopy[activeDemo].tag}</div>
                </div>
              </div>
            </motion.div>
          </div>
        </motion.section>

        <section className="cost-of-distance">
          <div className="distance-copy"><span className="section-kicker section-kicker--light">THE GAP WE WANT TO CLOSE</span><h2>News travels fast.<br /><em>Understanding should too.</em></h2><p>A story can matter deeply and still feel far away when it’s written in a language you don’t read comfortably. BharatVoice is built to bring the story closer, while keeping its source in reach.</p><Link href="/login" className="distance-link">See what’s possible <ArrowRight size={15} /></Link></div>
          <div className="distance-visual" aria-hidden="true"><div className="distance-ring distance-ring-one" /><div className="distance-ring distance-ring-two" /><div className="distance-ring distance-ring-three" /><div className="distance-center"><AudioLines size={34} /><span>CONTEXT<br />FOR ALL</span></div><span className="distance-word distance-word-one">समाचार</span><span className="distance-word distance-word-two">খবর</span><span className="distance-word distance-word-three">செய்தி</span><span className="distance-word distance-word-four">వార్తలు</span></div>
        </section>

        <motion.section className="steps-section" id="how-it-works" initial="hidden" whileInView="visible" viewport={{ once: true, amount: .12 }} variants={sectionReveal}>
          <div className="steps-heading"><div><span className="section-kicker">THE READING FLOW</span><h2>From page<br />to <em>perspective.</em></h2></div><p>A simple, connected flow. No need to choose between understanding a story and staying close to its source.</p></div>
          <div className="steps-list">{steps.map((step, index) => { const Icon = step.icon; return <motion.article key={step.number} className="steps-row" initial={reduceMotion ? false : { opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: .05, margin: "0px 0px -8% 0px" }} transition={{ duration: .55, delay: index * .1 }}><span className="steps-number">{step.number}</span><span className="steps-icon"><Icon size={22} /></span><div className="steps-copy"><h3>{step.title}</h3><p>{step.description}</p></div><ArrowUpRightIcon /></motion.article>; })}</div>
        </motion.section>

        <section className="language-marquee-section" id="languages">
          <div className="language-marquee-head"><span className="section-kicker section-kicker--light">MANY VOICES. EQUAL DIGNITY.</span><h2>India speaks in <em>many scripts.</em></h2><p>Explore language support across OCR, translation and speech. Availability varies by feature—and we show you where.</p><Link href="/languages" className="language-library-link">Explore language support <ArrowRight size={15} /></Link></div>
          <div className="language-marquee" aria-label="Indian language scripts"><div className="language-marquee-track">{[...languages, ...languages].map((word, i) => <span key={i}>{word}<i>✳</i></span>)}</div></div>
          <div className="language-marquee-bottom"><span>LANGUAGE IS NOT A SETTING. IT IS BELONGING.</span><span>BHARATVOICE / INDIA</span></div>
        </section>

        <motion.section className="mission-section" id="about" initial="hidden" whileInView="visible" viewport={{ once: true, amount: .04, margin: "0px 0px -8% 0px" }} variants={sectionReveal}>
          <div className="mission-stamp"><AudioLines size={32} /><span>BHARAT<br />VOICE</span><small>BUILT FOR MANY VOICES</small></div>
          <div className="mission-copy"><span className="section-kicker">THE IDEA BEHIND BHARATVOICE</span><h2>Technology should bring the neighbourhood <em>closer.</em></h2><p>News should be understandable to everyone, regardless of the language they speak. BharatVoice helps readers explore newspaper stories, separate the signal from the noise, and access grounded summaries in the languages they know best. Every reader deserves the context to understand what is happening around them.</p></div>
          <div className="mission-note"><Quote size={20} /><strong>Keep the story. Bring it closer.</strong><span>Built to improve through careful evaluation, better data and the communities whose languages it represents.</span></div>
        </motion.section>

        <motion.section className="faq-section" id="faq" initial="hidden" whileInView="visible" viewport={{ once: true, amount: .03, margin: "0px 0px -8% 0px" }} variants={sectionReveal}>
          <div className="faq-heading"><span className="section-kicker">GOOD TO KNOW</span><h2>Before you <em>explore.</em></h2><p>Clear answers about what BharatVoice can do today—and where support is still growing.</p></div>
          <div className="faq-list">{faqs.map((faq, index) => <div className={openFaq === index ? "faq-item is-open" : "faq-item"} key={faq.q}><button type="button" aria-expanded={openFaq === index} onClick={() => setOpenFaq(openFaq === index ? null : index)}><span className="faq-index">0{index + 1}</span><strong>{faq.q}</strong><ChevronDown size={18} /></button>{openFaq === index && <motion.p initial={reduceMotion ? false : { opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} transition={{ duration: .28 }}>{faq.a}</motion.p>}</div>)}</div>
        </motion.section>

        <section className="closing-cta">
          <div className="closing-orbit closing-orbit-one" /><div className="closing-orbit closing-orbit-two" />
          <span className="section-kicker section-kicker--light">YOUR NEXT STORY STARTS HERE</span>
          <h2>Read beyond<br /><em>the language.</em></h2>
          <p>Bring your newspaper. We’ll help you find your way through it.</p>
          <Link href="/login" className="kinetic-primary">Enter BharatVoice <ArrowRight size={16} /></Link>
          <div className="closing-caption">NEWS · CONTEXT · ACCESS · BHARATVOICE ·</div>
        </section>
      </main>

      <footer className="kinetic-footer">
        <div className="kinetic-footer-main"><Link href="/" className="cinematic-brand"><span className="cinematic-brand-mark"><AudioLines size={20} /></span><span className="cinematic-brand-type">bharat<span>voice</span><small>NEWS. IN YOUR LANGUAGE.</small></span></Link><p>Language should never be the barrier.</p><Link href="/login" className="footer-enter">Explore the workspace <ArrowRight size={15} /></Link></div>
        <div className="kinetic-footer-bottom"><span>© 2026 BharatVoice · Product prototype</span><span>Made with care for many voices.</span><div><a href="mailto:replyeshab@gmail.com"><Mail size={14} /> Email</a></div></div>
      </footer>
    </div>
  );
}

function ArrowUpRightIcon() {
  return <ArrowRight className="steps-arrow" size={19} />;
}
