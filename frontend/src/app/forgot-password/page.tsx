"use client";

import Link from "next/link";
import { useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, ArrowRight, AudioLines, LoaderCircle, Mail, ShieldCheck } from "lucide-react";
import { ApiError, api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSubmitted(false);
    try {
      await api<{ message: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setSubmitted(true);
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "We could not prepare the recovery email.";
      if (caught instanceof ApiError && caught.status === 503) {
        setError("Password recovery email is not enabled on this deployment yet. The project owner needs to configure the email service in Render.");
      } else {
        setError(message);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-experience auth-experience--recovery">
      <aside className="auth-story-panel">
        <div className="auth-story-glow auth-story-glow--one" />
        <div className="auth-story-glow auth-story-glow--two" />
        <Link href="/" className="auth-brand"><span><AudioLines size={21} /></span><strong>bharat<span>voice</span></strong></Link>
        <div className="auth-story-copy">
          <span className="auth-kicker"><i /> A LITTLE HELP GETS YOU HOME</span>
          <h1>Your stories<br />are still <em>here.</em></h1>
          <p>We’ll help you find your way back to your language workspace.</p>
        </div>
        <div className="auth-story-bottom"><span className="auth-story-rule" /><p>Every voice belongs.<br />And so does yours.</p><small>BHARAT VOICE · ACCOUNT SUPPORT</small></div>
      </aside>

      <main className="auth-form-panel">
        <motion.section className="auth-form-card recovery-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
          <Link href="/login" className="auth-back-link"><ArrowLeft size={15} /> Back to sign in</Link>
          <div className="auth-form-heading">
            <span className="auth-form-icon"><Mail size={19} /></span>
            <span className="auth-kicker auth-kicker--red">ACCOUNT RECOVERY</span>
            <h2>Forgot your password?</h2>
            <p>Enter the email connected to your account. We’ll send a one-time reset link if the account exists.</p>
          </div>

          <form onSubmit={submit}>
            <div className="auth-field">
              <label htmlFor="recovery-email">Email address</label>
              <input
                id="recovery-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => { setEmail(event.target.value); setSubmitted(false); setError(""); }}
                placeholder="you@example.com"
              />
            </div>
            <div className="recovery-disclaimer"><ShieldCheck size={16} /><p>Reset links expire after 30 minutes and can only be used once. For your security, the page does not reveal whether an email has an account.</p></div>
            {error && <div className="auth-error" role="alert">{error}</div>}
            {submitted ? (
              <div className="auth-success" role="status">If an active account exists for this address, a reset link has been sent. Check your inbox and spam folder.</div>
            ) : (
              <button className="auth-submit" type="submit" disabled={busy}>
                {busy ? <><LoaderCircle size={17} className="animate-spin" /> Sending…</> : <>Send reset link <ArrowRight size={16} /></>}
              </button>
            )}
          </form>
          <div className="auth-switch-note">Remembered it? <Link href="/login">Return to sign in</Link></div>
        </motion.section>
        <footer className="auth-footer">© 2026 Bharat Voice <span>·</span> Built for many voices</footer>
      </main>
    </div>
  );
}
