"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AudioLines, BookOpenText, CircleHelp, Clock3, FileScan, Languages, LayoutDashboard, LogOut, Menu, MessageCircleQuestion, Moon, PlayCircle, Search, Settings2, Sun, X } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";

const workspaceLinks = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/scan", label: "Notes & PDFs", icon: FileScan },
];

const learningLinks = [
  { href: "/summaries", label: "Study summaries", icon: BookOpenText },
  { href: "/ask", label: "Ask your materials", icon: MessageCircleQuestion },
  { href: "/translate", label: "Translate", icon: Languages },
  { href: "/video", label: "Video learning", icon: PlayCircle },
];

const libraryLinks = [
  { href: "/history", label: "My library", icon: Clock3 },
];

const allLinks = [...workspaceLinks, ...learningLinks, ...libraryLinks];

function NavigationGroup({ label, links, pathname }: {
  label: string;
  links: typeof allLinks;
  pathname: string;
}) {
  return (
    <div className="sidebar-section">
      <span className="sidebar-label">{label}</span>
      <nav aria-label={label}>
        {links.map(({ href, label: linkLabel, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          return (
            <Link key={href} href={href} className={`nav-link ${active ? "nav-active" : ""}`}>
              <Icon size={18} strokeWidth={1.8} />
              <span>{linkLabel}</span>
              {href === "/scan" && <span className="nav-shortcut">⌘ K</span>}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}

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

  const currentPage = allLinks.find((item) => pathname === item.href || pathname.startsWith(item.href + "/"));
  const breadcrumb = currentPage?.label ?? (pathname === "/settings" ? "Settings" : "Workspace");

  return (
    <div className="workspace-root">
      {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <Link href="/dashboard" className="brand-lockup">
          <span className="brand-symbol"><AudioLines size={21} strokeWidth={2.3} /></span>
          <span><strong>bharat voice</strong><small>STUDY IN YOUR LANGUAGE</small></span>
        </Link>
        <NavigationGroup label="WORKSPACE" links={workspaceLinks} pathname={pathname} />
        <NavigationGroup label="LEARNING TOOLS" links={learningLinks} pathname={pathname} />
        <div className="sidebar-bottom">
          <NavigationGroup label="YOUR LIBRARY" links={libraryLinks} pathname={pathname} />
          <div className="sidebar-note">
            <div className="note-icon"><BookOpenText size={17} /></div>
            <strong>Learn at your pace.</strong>
            <p>Keep your notes, explanations and translated lessons connected.</p>
            <Link href="/settings">Language & video setup <span>↗</span></Link>
          </div>
          <Link href="/settings" className={`nav-link ${pathname === "/settings" ? "nav-active" : ""}`}><Settings2 size={18} /><span>Settings</span></Link>
          <div className="user-card">
            <div className="avatar">{user.full_name.slice(0, 1).toUpperCase()}</div>
            <div className="user-meta"><strong>{user.full_name}</strong><small>{user.email}</small></div>
            <button title="Sign out" aria-label="Sign out" className="icon-button subtle" onClick={() => void signOut()}><LogOut size={16} /></button>
          </div>
        </div>
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={19} /></button>
          <div className="breadcrumb"><span>Workspace</span><span className="breadcrumb-slash">/</span><strong>{breadcrumb}</strong></div>
          <div className="topbar-actions">
            <button className={`search-trigger ${searchOpen ? "searching" : ""}`} onClick={() => setSearchOpen((open) => !open)}><Search size={16} /><span>Search</span><kbd>⌘ K</kbd></button>
            <button className="icon-button" onClick={toggleTheme} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}>{theme === "light" ? <Moon size={18} /> : <Sun size={18} />}</button>
            <button className="help-button" onClick={() => router.push("/settings")}><CircleHelp size={17} /><span>Help</span></button>
          </div>
        </header>
        {searchOpen && <div className="quick-search"><div className="quick-search-inner"><Search size={18} /><input autoFocus placeholder="Search your study materials…" aria-label="Search workspace" onKeyDown={(event) => { if (event.key === "Escape") setSearchOpen(false); if (event.key === "Enter") router.push("/history"); }} /><span>Press enter to view your library</span><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="Close search"><X size={17} /></button></div></div>}
        <main className="workspace-content">{children}</main>
        <footer className="workspace-footer"><span>BHARAT VOICE</span><span>Learn beyond language barriers <span className="footer-heart">♥</span></span><span>Private by design</span></footer>
      </div>
    </div>
  );
}
