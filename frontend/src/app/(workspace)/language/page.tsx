"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, Info, Languages, Search, Sparkles } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { api, type LanguageRecord } from "@/lib/api";

const groups = [
  { id: "major", title: "Major regional languages", detail: "Languages for the first product rollout.", symbol: "01" },
  { id: "northeast", title: "Northeast India", detail: "A diverse language landscape with different scripts and speech needs.", symbol: "02" },
  { id: "tribal", title: "Indigenous & tribal languages", detail: "Research-first coverage that needs local review, better corpora and dialect-aware evaluation.", symbol: "03" },
] as const;

const capabilities = [
  { key: "ocr", label: "OCR" },
  { key: "translation", label: "Translation" },
  { key: "speech_recognition", label: "Speech to text" },
  { key: "text_to_speech", label: "Text to speech" },
] as const;

type Filter = "all" | "configured" | "research";

function capabilityLabel(status: string) {
  if (status === "available") return "Available";
  if (status === "configured") return "Configured";
  if (status === "configured_unvalidated") return "Configured · unvalidated";
  if (status === "provider_model_listed") return "Model listed";
  if (status === "client_dependent") return "Device dependent";
  if (status === "research_required") return "Research needed";
  return "Not configured";
}

function isConfigured(language: LanguageRecord) {
  return capabilities.some(({ key }) => ["available", "configured", "configured_unvalidated"].includes(language.capabilities[key].status));
}

export default function LanguagesPage() {
  const [languages, setLanguages] = useState<LanguageRecord[]>([]);
  const [note, setNote] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    api<{ languages: LanguageRecord[]; note: string }>("/languages")
      .then((result) => {
        if (!active) return;
        setLanguages(result.languages);
        setNote(result.note);
      })
      .catch(() => { if (active) setFailed(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    function focusSearch(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const isTyping = target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
      if (event.key === "/" && !isTyping) {
        event.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("keydown", focusSearch);
    return () => window.removeEventListener("keydown", focusSearch);
  }, []);

  const filtered = useMemo(() => languages.filter((language) => {
    const term = query.trim().toLowerCase();
    const matchesQuery = !term || [language.name, language.native, language.code, language.script ?? ""].some((value) => value.toLowerCase().includes(term));
    const matchesFilter = filter === "all" || (filter === "configured" ? isConfigured(language) : !isConfigured(language));
    return matchesQuery && matchesFilter;
  }), [languages, query, filter]);

  return (
    <div className="language-library-page">
      <PageTitle
        eyebrow="LANGUAGE LIBRARY"
        title="Many languages. Honest capabilities."
        subtitle="Explore the scripts and tools represented in Bharat Voice. OCR, translation and speech are assessed separately — a language listing is never a promise that every feature is production-ready."
        action={<StatusPill tone="info">{loading ? "Loading…" : `${languages.length} profiles`}</StatusPill>}
      />

      <div className="language-library-note"><span><Info size={16} /></span><p><strong>Clarity over inflated claims.</strong> A model listed by a provider is not proof of dialect accuracy. We show the current capability status for each feature so the gaps are visible too.</p></div>

      <div className="language-library-toolbar">
        <label className="language-search"><Search size={17} /><input ref={searchRef} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by language, native name or code" aria-label="Search languages" /><kbd>/</kbd></label>
        <div className="language-filter" role="group" aria-label="Filter languages">
          <button type="button" className={filter === "all" ? "selected" : ""} onClick={() => setFilter("all")}>All languages</button>
          <button type="button" className={filter === "configured" ? "selected" : ""} onClick={() => setFilter("configured")}>Configured</button>
          <button type="button" className={filter === "research" ? "selected" : ""} onClick={() => setFilter("research")}>Research first</button>
        </div>
      </div>

      {loading ? (
        <div className="language-library-state"><span className="loading-orb" /><p>Loading the language registry…</p></div>
      ) : failed ? (
        <div className="language-library-state language-library-state--error"><Languages size={24} /><strong>Could not reach the language registry.</strong><p>Check that the API is available, then reload this page.</p></div>
      ) : filtered.length === 0 ? (
        <div className="language-library-state"><Search size={24} /><strong>No matching languages.</strong><p>Try a different search term or reset the filter.</p><button className="btn btn-secondary" type="button" onClick={() => { setQuery(""); setFilter("all"); }}>Clear filters</button></div>
      ) : (
        groups.map((group) => {
          const items = filtered.filter((language) => language.group === group.id);
          if (!items.length) return null;
          return (
            <motion.section className="language-library-group" key={group.id} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
              <div className="language-library-group-head"><div><span>{group.symbol} / LANGUAGE CLUSTER</span><h2>{group.title}</h2><p>{group.detail}</p></div><StatusPill>{items.length} {items.length === 1 ? "language" : "languages"}</StatusPill></div>
              <div className="language-library-grid">
                {items.map((language, index) => (
                  <motion.article className="language-profile-card" key={language.code} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.035, duration: 0.3 }} whileHover={{ y: -3 }}>
                    <div className="language-profile-top"><span className="language-native" lang={language.code}>{language.native}</span><span className="language-code">{language.code.toUpperCase()}</span></div>
                    <h3>{language.name}</h3>
                    {language.script && <p className="language-script-note">{language.script}</p>}
                    <div className="language-capabilities">
                      {capabilities.map(({ key, label }) => {
                        const status = language.capabilities[key].status;
                        const tone = ["available", "configured"].includes(status) ? "ready" : status === "configured_unvalidated" || status === "provider_model_listed" ? "caution" : "muted";
                        return <div className="language-capability-row" key={key}><span>{label}</span><span className={`language-capability-state ${tone}`}><i />{capabilityLabel(status)}</span></div>;
                      })}
                    </div>
                    {language.ecosystem_reference && <p className="language-reference">{language.ecosystem_reference}</p>}
                  </motion.article>
                ))}
              </div>
            </motion.section>
          );
        })
      )}

      <div className="language-library-footnote"><CheckCircle2 size={16} /><p>{note || "Capabilities are reported by the backend registry and should be validated with real regional content before public claims are made."}</p><span><Sparkles size={15} /> Made to grow</span></div>
    </div>
  );
}
