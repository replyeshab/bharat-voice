"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowLeft, ArrowRight, AudioLines, CheckCircle2, Eye, EyeOff, LoaderCircle, LockKeyhole } from "lucide-react";
import { api } from "@/lib/api";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const query = new URLSearchParams(window.location.search);
    const resetToken = fragment.get("token") ?? query.get("token") ?? "";
    setToken(resetToken);

    // The bearer token is needed only for the reset POST. Remove it from browser
    // history immediately so it is less likely to be copied, screenshotted or
    // exposed by a later navigation.
    window.history.replaceState(window.history.state, "", window.location.pathname);
  }, []);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!token) {
      setError("This reset link is missing its token. Request a new reset link.");
      return;
    }
    if (password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await api<{ message: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, password }),
      });
      setDone(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "This reset link could not be used. Request a new one.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-experience auth-experience--recovery">
      <aside className="auth-story-panel">
        <div className="auth-story-glow auth-story-glow--one" /><div className="auth-story-glow auth-story-glow--two" />
        <Link href="/" className="auth-brand"><span><AudioLines size={21} /></span><strong>bharat<span>voice</span></strong></Link>
        <div className="auth-story-copy"><span className="auth-kicker"><i /> A FRESH START</span><h1>Back to your<br /><em>reading desk.</em></h1><p>Choose a new password and continue exploring stories in the languages around you.</p></div>
        <div className="auth-story-bottom"><span className="auth-story-rule" /><p>Language should open doors,<br />never close them.</p><small>BHARAT VOICE · ACCOUNT SECURITY</small></div>
      </aside>

      <main className="auth-form-panel">
        <motion.section className="auth-form-card recovery-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
          <Link href="/login" className="auth-back-link"><ArrowLeft size={15} /> Back to sign in</Link>
          <div className="auth-form-heading">
            <span className="auth-form-icon"><LockKeyhole size={19} /></span>
            <span className="auth-kicker auth-kicker--red">SET A NEW PASSWORD</span>
            <h2>Make it yours again.</h2>
            <p>Use at least 12 characters. The reset link expires after 30 minutes and works once.</p>
          </div>

          {done ? (
            <>
              <div className="auth-success" role="status"><CheckCircle2 size={16} style={{ display: "inline", verticalAlign: "middle", marginRight: 7 }} />Your password has been updated. Other existing sessions have been invalidated.</div>
              <Link className="auth-submit auth-submit--link" href="/login">Sign in with your new password <ArrowRight size={16} /></Link>
            </>
          ) : (
            <form onSubmit={submit}>
              <div className="auth-field">
                <label htmlFor="new-password">New password</label>
                <div className="auth-password-wrap">
                  <input id="new-password" type={showPassword ? "text" : "password"} autoComplete="new-password" minLength={12} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 12 characters" />
                  <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
                </div>
              </div>
              <div className="auth-field">
                <label htmlFor="confirm-password">Confirm new password</label>
                <input id="confirm-password" type={showPassword ? "text" : "password"} autoComplete="new-password" minLength={12} maxLength={128} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} placeholder="Enter the same password again" />
              </div>
              {error && <div className="auth-error" role="alert">{error}</div>}
              <button className="auth-submit" type="submit" disabled={busy || !token}>
                {busy ? <><LoaderCircle size={17} className="animate-spin" /> Updating…</> : <>Update password <ArrowRight size={16} /></>}
              </button>
              {!token && <p className="auth-field-hint" style={{ marginTop: 12 }}>No reset token was found in this URL. Request a fresh link from the forgot-password page.</p>}
            </form>
          )}
          <div className="auth-switch-note">Need another link? <Link href="/forgot-password">Request password recovery</Link></div>
        </motion.section>
        <footer className="auth-footer">© 2026 Bharat Voice <span>·</span> Built for many voices</footer>
      </main>
    </div>
  );
}
