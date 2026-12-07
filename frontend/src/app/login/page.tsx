"use client";

import Link from "next/link";
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ArrowLeft, ArrowRight, AudioLines, Eye, EyeOff, LoaderCircle, Mail, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

export default function LoginPage() {
  const { signIn, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") await signIn(email, password);
      else await register(fullName, email, password);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "We could not complete your request. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-experience">
      <motion.aside className="auth-story-panel" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.6 }}>
        <div className="auth-story-glow auth-story-glow--one" /><div className="auth-story-glow auth-story-glow--two" />
        <motion.div
          className="auth-voice-orb"
          aria-hidden="true"
          animate={{ y: [0, -13, 0], rotate: [0, 7, 0], scale: [1, 1.035, 1] }}
          transition={{ duration: 7, repeat: Infinity, ease: "easeInOut" }}
        >
          <motion.span
            className="auth-voice-orb-core"
            animate={{ scale: [1, 1.08, 1], opacity: [0.76, 1, 0.76] }}
            transition={{ duration: 3.4, repeat: Infinity, ease: "easeInOut" }}
          />
          <AudioLines size={31} strokeWidth={1.5} />
        </motion.div>
        <Link href="/" className="auth-brand"><span><AudioLines size={21} /></span><strong>bharat<span>voice</span></strong></Link>
        <div className="auth-story-copy">
          <span className="auth-kicker"><i /> THE WORLD, IN YOUR WORDS</span>
          <h1>Stay close to<br />every <em>local story.</em></h1>
          <p>Wherever life takes you, the language around you should feel like an invitation — not a wall.</p>
        </div>
        <div className="auth-story-bottom"><span className="auth-story-rule" /><p>“Language should open doors,<br />never close them.”</p><small>BHARAT VOICE · A MULTILINGUAL NEWS COMPANION</small></div>
      </motion.aside>

      <main className="auth-form-panel">
        <motion.form className="auth-form-card" onSubmit={submit} initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.55, delay: 0.08 }}>
          <Link href="/" className="auth-back-link"><ArrowLeft size={15} /> Back to home</Link>
          <Link href="/" className="auth-mobile-brand" aria-label="Bharat Voice home"><span className="auth-mobile-brand-symbol"><AudioLines size={20} strokeWidth={2.2} /></span><strong>bharat<span>voice</span></strong></Link>
          <div className="auth-form-heading"><span className="auth-form-icon"><Mail size={19} /></span><span className="auth-kicker auth-kicker--red">YOUR READING DESK AWAITS</span><h2>{mode === "login" ? "Welcome back." : "A place for every voice."}</h2><p>{mode === "login" ? "Sign in and pick up where your stories left off." : "Create an account to start exploring your language workspace."}</p></div>

          <div className="auth-mode-switch" role="tablist" aria-label="Account access">
            <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "active" : ""} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
            <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "active" : ""} onClick={() => { setMode("register"); setError(""); }}>Create account</button>
          </div>

          <AnimatePresence mode="wait">
            {mode === "register" && (
              <motion.div className="auth-field" key="full-name" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                <label htmlFor="full-name">Your name</label>
                <input id="full-name" autoComplete="name" required minLength={2} maxLength={120} value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="How should we address you?" />
              </motion.div>
            )}
          </AnimatePresence>

          <div className="auth-field"><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></div>
          <div className="auth-field"><div className="auth-label-row"><label htmlFor="password">Password</label>{mode === "login" && <Link href="/forgot-password">Forgot password?</Link>}</div><div className="auth-password-wrap"><input id="password" type={showPassword ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 12 : 1} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Enter your password"} /><button type="button" onClick={() => setShowPassword((show) => !show)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>{mode === "register" && <small className="auth-field-hint">Use at least 12 characters for your password.</small>}</div>

          {error && <motion.div className="auth-error" role="alert" initial={{ opacity: 0, y: -5 }} animate={{ opacity: 1, y: 0 }}>{error}</motion.div>}
          <button className="auth-submit" type="submit" disabled={busy}>{busy ? <><LoaderCircle size={17} className="animate-spin" /> Please wait…</> : <>{mode === "login" ? "Sign in to Bharat Voice" : "Create your account"}<ArrowRight size={16} /></>}</button>
          <div className="auth-privacy-note"><ShieldCheck size={15} /> Your session is protected by an HttpOnly cookie. Never share your password.</div>
          <div className="auth-switch-note">{mode === "login" ? "New to Bharat Voice?" : "Already have an account?"}<button type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>{mode === "login" ? "Create an account" : "Sign in"}</button></div>
        </motion.form>
        <footer className="auth-footer">© 2026 Bharat Voice <span>·</span> Built for many voices</footer>
      </main>
    </div>
  );
}
