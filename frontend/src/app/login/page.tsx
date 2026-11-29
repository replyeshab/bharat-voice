"use client";
import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, AudioLines, LoaderCircle } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

export default function LoginPage() {
  const { signIn, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { if (mode === "login") await signIn(email, password); else await register(fullName, email, password); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not complete sign in"); }
    finally { setBusy(false); }
  }
  return <div className="login-wrap"><aside className="login-aside"><Link href="/" className="public-brand" style={{color:"#f4f6f0"}}><span className="public-brand-mark"><AudioLines size={18} /></span>bharat voice</Link><div><h1>Find your place in every local story.</h1><p>A more inclusive way to stay connected to the communities around you—wherever life takes you.</p></div><div className="login-aside-quote">“Language should open doors, never close them.”</div></aside><main className="login-panel"><form className="login-form" onSubmit={submit}><Link href="/" className="text-link" style={{display:"inline-flex",alignItems:"center",gap:5,marginBottom:22}}><ArrowLeft size={13} /> Back to home</Link><h2>{mode === "login" ? "Welcome back." : "Create your account."}</h2><p>{mode === "login" ? "Sign in to continue to your language workspace." : "Start making regional news more accessible."}</p>{mode === "register" && <div className="form-field"><label className="form-label" htmlFor="full-name">Your name</label><input id="full-name" className="field" autoComplete="name" required minLength={2} maxLength={120} value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="How should we address you?" /></div>}<div className="form-field"><label className="form-label" htmlFor="email">Email address</label><input id="email" className="field" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@example.com" /></div><div className="form-field"><label className="form-label" htmlFor="password">Password</label><input id="password" className="field" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 12 : 1} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Enter your password"} /></div>{error && <div className="alert alert-danger" role="alert">{error}</div>}<button className="btn btn-primary" type="submit" disabled={busy}>{busy ? <><LoaderCircle size={15} className="animate-spin" /> Please wait…</> : mode === "login" ? "Sign in" : "Create account"}</button><div className="login-switch">{mode === "login" ? "New to Bharat Voice? " : "Already have an account? "}<button type="button" onClick={()=>{setMode(mode === "login" ? "register" : "login");setError("")}}>{mode === "login" ? "Create an account" : "Sign in"}</button></div><p className="field-help" style={{textAlign:"center",marginTop:20}}>Your session uses a secure, HttpOnly cookie. Never share your password.</p></form></main></div>;
}
