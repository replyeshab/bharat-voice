"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AudioLines, BookOpenText, CircleHelp, Clock3, FileScan, Globe2, GraduationCap, LayoutDashboard, LogOut, Menu, MessageCircle, Moon, Search, Settings2, Sun, X } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";

const links = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/learn", label: "Learning Studio", icon: GraduationCap },
  { href: "/scan", label: "Scan a newspaper", icon: FileScan },
  { href: "/reader", label: "Translation reader", icon: BookOpenText },
  { href: "/qa", label: "Ask a newspaper", icon: MessageCircle },
  { href: "/voice", label: "Speech translation", icon: Globe2 },
  { href: "/languages", label: "Language library", icon: Globe2 },
  { href: "/history", label: "Your history", icon: Clock3 },
];

export function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, signOut } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => { setMobileOpen(false); }, [pathname]);
  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) return <div className="auth-loading"><span className="loading-orb" /><p>Preparing your workspace…</p></div>;

  return <div className="workspace-root">
    {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
    <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
      <Link href="/dashboard" className="brand-lockup"><span className="brand-symbol"><AudioLines size={21} strokeWidth={2.3} /></span><span><strong>bharat voice</strong><small>LEARN IN YOUR LANGUAGE</small></span></Link>
      <div className="sidebar-section"><span className="sidebar-label">WORKSPACE</span><nav aria-label="Main navigation">{links.map(({ href, label, icon: Icon }) => <Link key={href} href={href} className={`nav-link ${pathname === href || (href === "/reader" && pathname.startsWith("/reader")) ? "nav-active" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{label}</span>{href === "/scan" && <span className="nav-shortcut">⌘ K</span>}</Link>)}</nav></div>
      <div className="sidebar-bottom"><div className="sidebar-note"><div className="note-icon"><Globe2 size={17} /></div><strong>Every language belongs.</strong><p>We’re growing support for voices that technology has left behind.</p><Link href="/languages">Explore languages <span>↗</span></Link></div><Link href="/settings" className={`nav-link ${pathname === "/settings" ? "nav-active" : ""}`}><Settings2 size={18} /><span>Settings</span></Link><div className="user-card"><div className="avatar">{user.full_name.slice(0, 1).toUpperCase()}</div><div className="user-meta"><strong>{user.full_name}</strong><small>{user.email}</small></div><button title="Sign out" aria-label="Sign out" className="icon-button subtle" onClick={() => void signOut()}><LogOut size={16} /></button></div></div>
    </aside>
    <div className="workspace-main"><header className="topbar"><button className="icon-button mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={19} /></button><div className="breadcrumb"><span>Workspace</span><span className="breadcrumb-slash">/</span><strong>{links.find((item) => pathname === item.href || (item.href !== "/dashboard" && pathname.startsWith(item.href + "/")))?.label ?? (pathname === "/settings" ? "Settings" : "Workspace")}</strong></div><div className="topbar-actions"><button className={`search-trigger ${searchOpen ? "searching" : ""}`} onClick={() => setSearchOpen((open) => !open)}><Search size={16} /><span>Search</span><kbd>⌘ K</kbd></button><button className="icon-button" onClick={toggleTheme} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}>{theme === "light" ? <Moon size={18} /> : <Sun size={18} />}</button><button className="help-button" onClick={() => router.push("/languages")}><CircleHelp size={17} /><span>Help</span></button></div></header>
      {searchOpen && <div className="quick-search"><div className="quick-search-inner"><Search size={18} /><input autoFocus placeholder="Search translations, documents or languages…" aria-label="Search workspace" onKeyDown={(event) => { if (event.key === "Escape") setSearchOpen(false); if (event.key === "Enter") router.push("/history"); }} /><span>Press enter to view history</span><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="Close search"><X size={17} /></button></div></div>}
      <main className="workspace-content">{children}</main>
      <footer className="workspace-footer"><span>BHARAT VOICE</span><span>Built for a country of many voices <span className="footer-heart">♥</span></span><span>Privacy-first · Accessible by design</span></footer>
    </div>
  </div>;
}
