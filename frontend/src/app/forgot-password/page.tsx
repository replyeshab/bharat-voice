"use client";

import Link from "next/link";
import { useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, ArrowRight, AudioLines, Mail, ShieldCheck } from "lucide-react";

const supportEmail = "replyeshab@gmail.com";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const mailto = `mailto:${supportEmail}?subject=${encodeURIComponent("Bharat Voice — account recovery")}&body=${encodeURIComponent(`Hello,\n\nPlease help me recover access to my Bharat Voice account.\nAccount email: ${email}\n\nThank you.`)}`;

  return (
    <div className="auth-experience auth-experience--recovery">
      <aside className="auth-story-panel">
        <div className="auth-story-glow auth-story-glow--one" /><div className="auth-story-glow auth-story-glow--two" />
        <Link href="/" className="auth-brand"><span><AudioLines size={21} /></span><strong>bharat<span>voice</span></strong></Link>
        <div className="auth-story-copy"><span className="auth-kicker"><i /> A LITTLE HELP GETS YOU HOME</span><h1>Your stories<br />are still <em>here.</em></h1><p>We’ll help you find your way back to your language workspace.</p></div>
        <div className="auth-story-bottom"><span className="auth-story-rule" /><p>Every voice belongs.<br />And so does yours.</p><small>BHARAT VOICE · ACCOUNT SUPPORT</small></div>
      </aside>
      <main className="auth-form-panel">
        <motion.section className="auth-form-card recovery-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
          <Link href="/login" className="auth-back-link"><ArrowLeft size={15} /> Back to sign in</Link>
          <div className="auth-form-heading"><span className="auth-form-icon"><Mail size={19} /></span><span className="auth-kicker auth-kicker--red">ACCOUNT RECOVERY</span><h2>Forgot your password?</h2><p>Enter the email connected to your account. We’ll help you contact the project owner for recovery.</p></div>
          <form onSubmit={(event) => { event.preventDefault(); setSubmitted(true); }}>
            <div className="auth-field"><label htmlFor="recovery-email">Email address</label><input id="recovery-email" type="email" autoComplete="email" required value={email} onChange={(event) => { setEmail(event.target.value); setSubmitted(false); }} placeholder="you@example.com" /></div>
            <div className="recovery-disclaimer"><ShieldCheck size={16} /><p>Automated password-reset emails are not connected in this prototype yet. This page won’t pretend to send a reset link.</p></div>
            {!submitted ? (
              <button className="auth-submit" type="submit">Prepare recovery request <ArrowRight size={16} /></button>
            ) : (
              <>
                <div className="auth-success" role="status">Your email is ready. Open your email app to send the recovery request securely.</div>
                <a className="auth-submit auth-submit--link" href={mailto}>Open email app <ArrowRight size={16} /></a>
              </>
            )}
          </form>
          <div className="auth-switch-note">Remembered it? <Link href="/login">Return to sign in</Link></div>
        </motion.section>
        <footer className="auth-footer">© 2026 Bharat Voice <span>·</span> Built for many voices</footer>
      </main>
    </div>
  );
}
