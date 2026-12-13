"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  Menu,
  X,
  AudioLines,
  BookOpenText,
  FileScan,
  Globe2,
  Languages,
  Mail,
  Mic2,
  ShieldCheck,
  Sparkles,
  Volume2,
} from "lucide-react";
import { LanguageSplash } from "@/components/language-splash";

const steps = [
  {
    number: "01",
    title: "Bring the page in",
    description: "Upload a Notes image, clipping or PDF and turn a printed page into readable text.",
    icon: FileScan,
  },
  {
    number: "02",
    title: "Video Translation in your native language",
    description: "Upload a video or download our chrome extention to get the real time video translation in your native langauge",
    icon: BookOpenText,
  },
  {
    number: "03",
    title: "Q&A",
    description: "Ask questions,get deep insights and conceptual understanding with images and formulas retained from your orginal notes",
    icon: Volume2,
  },
];

const languageWords = ["বাংলা", "हिन्दी", "ଓଡ଼ିଆ", "অসমীয়া", "தமிழ்", "తెలుగు", "ᱥᱟᱱᱛᱟᱲᱤ"];

const sectionReveal = {
  hidden: { opacity: 0, y: 28 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.65, ease: [0.22, 1, 0.36, 1] as const } },
};

export default function LandingPage() {
  const reduceMotion = useReducedMotion();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  return (
    <div className="public-page public-page--cinematic">
      <LanguageSplash autoDismiss />
      <header className={`cinematic-nav ${mobileNavOpen ? "cinematic-nav--open" : ""}`}>
        <Link href="/" className="cinematic-brand" aria-label="Bharat Voice home">
          <span className="cinematic-brand-mark"><AudioLines size={21} strokeWidth={2.1} /></span>
          <span className="cinematic-brand-type">bharat<span>voice</span><small>EDUCATION, IN YOUR LANGUAGE</small></span>
        </Link>
        <nav className="cinematic-nav-links" id="public-navigation" aria-label="Main navigation">
          <a href="#how-it-works" onClick={() => setMobileNavOpen(false)}>How it works</a>
          <a href="#languages" onClick={() => setMobileNavOpen(false)}>Language inclusion</a>
          <a href="#about" onClick={() => setMobileNavOpen(false)}>Our idea</a>
          <Link className="cinematic-nav-mobile-cta" href="/login" onClick={() => setMobileNavOpen(false)}>Enter workspace <ArrowRight size={15} /></Link>
        </nav>
        <Link className="cinematic-nav-cta" href="/login">Enter workspace <ArrowRight size={15} /></Link>
        <button
          type="button"
          className="cinematic-menu-toggle"
          aria-label={mobileNavOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={mobileNavOpen}
          aria-controls="public-navigation"
          onClick={() => setMobileNavOpen((open) => !open)}
        >
          {mobileNavOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>

      <main>
        <section className="cinematic-hero" aria-labelledby="hero-title">
          <div className="cinematic-video-backdrop" aria-hidden="true">
            {!reduceMotion && (
              <video className="cinematic-video" autoPlay muted loop playsInline preload="metadata">
                <source src="/bharat-voice-hero.mp4" type="video/mp4" />
              </video>
            )}
            <div className="cinematic-video-wash" />
            <div className="cinematic-grain" />
          </div>

          <div className="cinematic-hero-inner">
            <motion.div
              className="cinematic-hero-copy"
              initial={reduceMotion ? false : { opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.85, ease: "easeOut" }}
            >
              <div className="cinematic-eyebrow"><span className="eyebrow-pulse" /> A language-first companion</div>
              <h1 id="hero-title"><span>Language should</span><span>never be the</span><em>barrier.</em></h1>
              <p className="cinematic-hero-lede">
                The Education should be accessible, wherever you come from.
                Bharat Voice is building a simpler bridge from international languages to
                reading, understanding and listening in a native language.
              </p>
              <div className="cinematic-hero-actions">
                <motion.div whileHover={reduceMotion ? undefined : { y: -3, scale: 1.015 }} whileTap={reduceMotion ? undefined : { scale: 0.985 }}><Link href="/login" className="cinematic-button cinematic-button--red">Explore the workspace <ArrowRight size={16} /></Link></motion.div>
                <motion.a href="#how-it-works" className="cinematic-button cinematic-button--ghost" whileHover={reduceMotion ? undefined : { y: -3 }} whileTap={reduceMotion ? undefined : { scale: 0.98 }}>See how it works <ArrowDown size={15} /></motion.a>
              </div>
              <div className="cinematic-proofline"><ShieldCheck size={15} /> Honest capability labels · Built for multilingual India</div>
            </motion.div>

            <motion.div
              className="cinematic-hero-art"
              initial={reduceMotion ? false : { opacity: 0, scale: 0.94, y: 18 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              transition={{ duration: 1.05, delay: 0.12, ease: "easeOut" }}
              aria-label="A visual representation moving across languages"
            >
              <div className="hero-orbit hero-orbit--one" />
              <div className="hero-orbit hero-orbit--two" />
              <div className="hero-orbit hero-orbit--three" />
              <div className="hero-glass-card hero-glass-card--back"><span>THE LOCAL EDITION</span><i /><i /><i /><i /></div>
              <div className="hero-glass-card hero-glass-card--front">
                <div className="hero-card-top"><span className="hero-card-dot" /> BHARAT VOICE <span>01 / 03</span></div>
                <div className="hero-card-script">नमस्ते <span>↗</span></div>
                <div className="hero-card-rule" />
                <strong>Every voice<br />deserves a place.</strong>
                <small>READ · UNDERSTAND · LISTEN</small>
              </div>
              <div className="hero-float-label"><Globe2 size={15} /> MANY LANGUAGES. ONE SHARED STORY.</div>
            </motion.div>
          </div>
          <div className="cinematic-bottomline"><span>01 — A more connected India</span><span>Scroll to explore <ArrowDown size={13} /></span></div>
        </section>

        <motion.section className="cinematic-section cinematic-section--light" id="how-it-works" initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.12 }} variants={sectionReveal}>
          <div className="cinematic-section-head">
            <div><span className="section-kicker">A thoughtful little journey</span><h2>From a printed page<br />to <em>shared understanding.</em></h2></div>
            <p>From world class at your native language. Bharat Voice brings the essential steps into one calm, readable workspace.</p>
          </div>
          <div className="cinematic-step-grid">
            {steps.map((step, index) => {
              const Icon = step.icon;
              return (
                <motion.article
                  className="cinematic-step-card"
                  key={step.number}
                  initial={reduceMotion ? false : { opacity: 0, y: 22 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.2 }}
                  transition={{ duration: 0.5, delay: index * 0.08 }}
                  whileHover={reduceMotion ? undefined : { y: -7 }}
                >
                  <div className="cinematic-step-top"><span>{step.number}</span><span className="cinematic-step-icon"><Icon size={20} /></span></div>
                  <h3>{step.title}</h3>
                  <p>{step.description}</p>
                  <div className="cinematic-step-line" />
                </motion.article>
              );
            })}
          </div>
        </motion.section>

        <motion.section className="cinematic-language-band" id="languages" initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.12 }} variants={sectionReveal}>
          <div className="language-band-copy">
            <span className="section-kicker section-kicker--light">India does not speak in one voice</span>
            <h2>Every language<br />belongs here.</h2>
            <p>We are building around widely used Indian languages while making room for low-resource and tribal language research. Support differs by feature, so the language library shows OCR, translation and speech capabilities separately.</p>
            <Link href="/languages" className="cinematic-button cinematic-button--white">Explore the language library <ArrowRight size={15} /></Link>
          </div>
          <div className="language-band-visual" aria-label="Examples of Indian language scripts">
            {languageWords.map((word, index) => (
              <motion.span
                key={word}
                className={`language-word language-word--${index + 1}`}
                initial={reduceMotion ? false : { opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.45, delay: index * 0.055 }}
                whileHover={reduceMotion ? undefined : { scale: 1.12, rotate: index % 2 === 0 ? -3 : 3 }}
              >{word}</motion.span>
            ))}
            <span className="language-band-caption">One country. Many ways to say home.</span>
          </div>
        </motion.section>

        <motion.section className="cinematic-section cinematic-section--about" id="about" initial="hidden" whileInView="visible" viewport={{ once: true, amount: 0.16 }} variants={sectionReveal}>
          <div className="about-emblem"><Languages size={31} strokeWidth={1.3} /><span>BHARAT<br />VOICE</span></div>
          <div className="about-copy"><span className="section-kicker">The idea behind Bharat Voice</span><h2>Technology should bring the neighbourhood closer.</h2><p>The world is full of knowledge, but language should never determine who gets access to it.
BharatVoice bridges the language gap by making high-quality educational content accessible in the languages people understand best. We empower learners to explore, understand, and engage with knowledge in their native languages—making learning more inclusive, accessible, and meaningful.Because everyone deserves the opportunity to learn, grow, and access knowledge, regardless of the language they speak.</p></div>
          <div className="about-note"><Sparkles size={18} /><strong>Built with care.</strong><span>Designed to grow with better data, better evaluation and the communities whose languages it represents.</span></div>
        </motion.section>
      </main>

      <footer className="cinematic-footer">
        <div className="footer-brandline"><Link href="/" className="cinematic-brand"><span className="cinematic-brand-mark"><AudioLines size={20} /></span><span className="cinematic-brand-type">bharat<span>voice</span><small>NEWS, IN YOUR LANGUAGE</small></span></Link><span className="footer-mantra">Language should never be the barrier.</span></div>
        <div className="footer-bottomline">
          <span>© 2026 Bharat Voice · Product prototype</span>
          <span className="footer-credit">Made by <strong>Esha Banerjee</strong> <span>(aka velvet.exe)</span></span>
          <div className="footer-contact"><a href="tel:+918274018178"><Mic2 size={14} /> Call</a><a href="mailto:replyeshab@gmail.com"><Mail size={14} /> Email</a></div>
        </div>
      </footer>
    </div>
  );
}
