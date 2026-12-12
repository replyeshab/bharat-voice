"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { Copy, KeyRound, Moon, ShieldCheck, Sun, Trash2, UserRound } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import { languageOptions } from "@/lib/languages";

type ExtensionTokenResponse = {
  token: string;
  expires_in: number;
  scope: string;
};

export default function SettingsPage() {
  const { user, signOut } = useAuth();
  const { theme, toggleTheme, largeText, setLargeText } = useTheme();
  const router = useRouter();
  const [preferredLanguage, setPreferredLanguage] = useState(user?.preferred_language ?? "en");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [extensionToken, setExtensionToken] = useState("");
  const [extensionTokenBusy, setExtensionTokenBusy] = useState(false);
  const [extensionTokenMessage, setExtensionTokenMessage] = useState("");

  async function saveLanguage() {
    setBusy(true);
    setMessage("");
    try {
      await api("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ preferred_language: preferredLanguage }),
      });
      setMessage("Preferred language saved.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save preference");
    } finally {
      setBusy(false);
    }
  }

  async function deleteAccount() {
    if (!window.confirm("Permanently delete your account, uploaded files, extracted text and processing history? This cannot be undone.")) return;
    setBusy(true);
    try {
      await api<void>("/auth/me", { method: "DELETE" });
      router.replace("/login");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not delete account");
    } finally {
      setBusy(false);
    }
  }

  async function generateExtensionToken() {
    setExtensionTokenBusy(true);
    setExtensionTokenMessage("");
    setExtensionToken("");
    try {
      const result = await api<ExtensionTokenResponse>("/auth/extension-token", { method: "POST" });
      setExtensionToken(result.token);
      setExtensionTokenMessage("Temporary connection token generated. It expires in five minutes.");
    } catch (error) {
      setExtensionTokenMessage(error instanceof Error ? error.message : "Could not generate the extension token.");
    } finally {
      setExtensionTokenBusy(false);
    }
  }

  async function copyExtensionToken() {
    if (!extensionToken) return;
    try {
      await navigator.clipboard.writeText(extensionToken);
      setExtensionTokenMessage("Token copied. Paste it into the BharatVoice Live Chrome extension.");
    } catch {
      setExtensionTokenMessage("Copy is unavailable in this browser. Select and copy the token manually.");
    }
  }

  return (
    <>
      <PageTitle
        eyebrow="PREFERENCES & PRIVACY"
        title="Make it feel like yours."
        subtitle="Manage how Bharat Voice looks, how your documents are handled, and how the browser extension connects."
      />
      <div className="settings-grid">
        <section className="card settings-card">
          <h3>Appearance & reading</h3>
          <p>Set up a comfortable reading experience.</p>
          <div className="setting-row">
            <div><strong>Dark mode</strong><small>Use a softer palette in low light.</small></div>
            <button className="btn btn-secondary" onClick={toggleTheme}>
              {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
              {theme === "light" ? "Turn on" : "Turn off"}
            </button>
          </div>
          <div className="setting-row">
            <div><strong>Larger reading text</strong><small>Increase text size in the translation reader.</small></div>
            <input className="toggle" type="checkbox" checked={largeText} onChange={(event) => setLargeText(event.target.checked)} aria-label="Larger reading text" />
          </div>
        </section>

        <section className="card settings-card">
          <h3>Language preference</h3>
          <p>The destination language you use most often.</p>
          <label className="form-label" htmlFor="preferred-language">Preferred language</label>
          <select id="preferred-language" className="field" value={preferredLanguage} onChange={(event) => setPreferredLanguage(event.target.value)}>
            <option value="en">English</option>
            {languageOptions.filter((language) => language.code !== "en").map((language) => (
              <option key={language.code} value={language.code}>{language.native} — {language.name}</option>
            ))}
          </select>
          <button className="btn btn-primary" style={{ marginTop: 11 }} disabled={busy} onClick={() => void saveLanguage()}>Save preference</button>
        </section>

        <section className="card settings-card">
          <h3>Your account</h3>
          <p>Account details for the active session.</p>
          <div className="setting-row">
            <div><strong>{user?.full_name}</strong><small>{user?.email}</small></div>
            <StatusPill tone="success">Signed in</StatusPill>
          </div>
          <div className="setting-row">
            <div><strong>Session security</strong><small>HttpOnly session cookie; no browser token storage.</small></div>
            <ShieldCheck size={17} color="var(--success)" />
          </div>
          <button className="btn btn-secondary" onClick={() => void signOut()}><UserRound size={14} /> Sign out</button>
        </section>

        <section id="browser-live" className="card settings-card">
          <h3>Connect BharatVoice Live</h3>
          <p>Generate a short-lived token to connect the Chrome extension to your BharatVoice account for live YouTube and supported video-tab voice-over.</p>
          <div className="setting-row">
            <div><strong>Browser audio processing</strong><small>After you start a session and consent, the extension sends selected-tab audio to speech and translation providers. Original tab speech is muted until you stop. The extension never receives your Sarvam API key.</small></div>
            <KeyRound size={17} color="var(--success)" />
          </div>
          <button className="btn btn-primary" disabled={extensionTokenBusy} onClick={() => void generateExtensionToken()}>
            <KeyRound size={14} /> {extensionTokenBusy ? "Generating…" : "Generate extension token"}
          </button>
          {extensionToken && (
            <>
              <label className="form-label" htmlFor="browser-extension-token">Temporary token · valid for five minutes</label>
              <textarea id="browser-extension-token" className="field" value={extensionToken} readOnly rows={3} style={{ width: "100%", resize: "vertical", fontFamily: "monospace", fontSize: 11 }} />
              <button className="btn btn-secondary" style={{ marginTop: 8 }} onClick={() => void copyExtensionToken()}>
                <Copy size={14} /> Copy token
              </button>
            </>
          )}
          {extensionTokenMessage && <p className="field-help" role="status">{extensionTokenMessage}</p>}
          <p className="field-help">The token is restricted to live translation, expires after five minutes, and cannot be used to call the normal BharatVoice APIs. Generate a fresh token when starting a new extension session.</p>
        </section>

        <section className="card settings-card">
          <h3>Privacy & your files</h3>
          <p>You are in control of your uploaded documents.</p>
          <div className="setting-row">
            <div><strong>Private by default</strong><small>Uploads are not publicly exposed.</small></div>
            <ShieldCheck size={17} color="var(--success)" />
          </div>
          <div className="setting-row">
            <div><strong>Delete documents</strong><small>Remove a document and its OCR text from history.</small></div>
            <Trash2 size={16} color="var(--muted)" />
          </div>
          <button className="btn btn-danger" disabled={busy} onClick={() => void deleteAccount()}><Trash2 size={14} /> Delete account and all data</button>
          {message && <p className="field-help" role="status">{message}</p>}
          <p className="field-help">Account deletion removes stored uploads and associated OCR/job records. Back up anything you need first.</p>
        </section>
      </div>
    </>
  );
}
