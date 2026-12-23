"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { motion, useReducedMotion, useScroll, useSpring } from "framer-motion";
import { AudioLines, BookOpenText, CircleHelp, Clock3, FileScan, Languages, LayoutDashboard, LogOut, Menu, MessageCircleQuestion, Moon, Search, Settings2, Sun, X } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";

const workspaceLinks = [
  { href: "/dashboard", label: "News desk", icon: LayoutDashboard },
  { href: "/scan", label: "Newspaper PDFs", icon: FileScan },
];
const newspaperLinks = [
  { href: "/summaries", label: "Summaries", icon: BookOpenText },
  { href: "/ask", label: "Ask BharatVoice", icon: MessageCircleQuestion },
  { href: "/translate", label: "Translate", icon: Languages },
];
const libraryLinks = [{ href: "/history", label: "My library", icon: Clock3 }];
const allLinks = [...workspaceLinks, ...newspaperLinks, ...libraryLinks];

function NavigationGroup({ label, links, pathname }: { label: string; links: typeof allLinks; pathname: string }) {
  const reduceMotion = useReducedMotion();
  return (
    <div className="sidebar-section">
      <span className="sidebar-label">{label}</span>
      <nav aria-label={label}>
        {links.map(({ href, label: linkLabel, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          return (
            <motion.div key={href} whileHover={reduceMotion ? undefined : { x: 4 }} transition={{ type: "spring", stiffness: 360, damping: 24 }}>
              <Link href={href} className={`nav-link ${active ? "nav-active" : ""}`} aria-current={active ? "page" : undefined}>
                <Icon size={18} strokeWidth={1.8} />
                <span>{linkLabel}</span>
                {href === "/scan" && <span className="nav-shortcut">⌘ K</span>}
              </Link>
            </motion.div>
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
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll();
  const smoothProgress = useSpring(scrollYProgress, { stiffness: 120, damping: 30, mass: 0.25 });

  useEffect(() => { setMobileOpen(false); }, [pathname]);
  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen((open) => !open);
      }
      if (event.key === "Escape") { setSearchOpen(false); setMobileOpen(false); }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (loading || !user) return <div className="auth-loading"><span className="loading-orb" /><p>Preparing your workspace…</p></div>;

  const currentPage = allLinks.find((item) => pathname === item.href || pathname.startsWith(item.href + "/"));
  const breadcrumb = currentPage?.label ?? (pathname === "/settings" ? "Settings" : "Workspace");

  return (
    <div className="workspace-root">
      <motion.div className="workspace-scroll-progress" style={{ scaleX: smoothProgress }} aria-hidden="true" />
      {mobileOpen && <motion.button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <Link href="/dashboard" className="brand-lockup">
          <motion.span className="brand-symbol" whileHover={reduceMotion ? undefined : { rotate: -9, scale: 1.08 }} transition={{ type: "spring", stiffness: 300, damping: 14 }}><AudioLines size={21} strokeWidth={2.3} /></motion.span>
          <span><strong>BharatVoice</strong><small>NEWS IN YOUR LANGUAGE</small></span>
        </Link>
        <NavigationGroup label="WORKSPACE" links={workspaceLinks} pathname={pathname} />
        <NavigationGroup label="NEWSPAPER TOOLS" links={newspaperLinks} pathname={pathname} />
        <div className="sidebar-bottom">
          <NavigationGroup label="YOUR LIBRARY" links={libraryLinks} pathname={pathname} />
          <div className="sidebar-note">
            <div className="note-icon"><BookOpenText size={17} /></div>
            <strong>Stay informed, in your language.</strong>
            <p>Keep your newspaper editions, stories and translations together.</p>
            <Link href="/settings">Language preferences <span>↗</span></Link>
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
            <button className={`search-trigger ${searchOpen ? "searching" : ""}`} onClick={() => setSearchOpen((open) => !open)} aria-expanded={searchOpen}><Search size={16} /><span>Search</span><kbd>⌘ K</kbd></button>
            <button className="icon-button" onClick={toggleTheme} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}>{theme === "light" ? <Moon size={18} /> : <Sun size={18} />}</button>
            <button className="help-button" onClick={() => router.push("/settings")}><CircleHelp size={17} /><span>Help</span></button>
          </div>
        </header>
        {searchOpen && <motion.div className="quick-search" initial={reduceMotion ? false : { opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}><div className="quick-search-inner"><Search size={18} /><input autoFocus placeholder="Search your newspapers…" aria-label="Search workspace" onKeyDown={(event) => { if (event.key === "Escape") setSearchOpen(false); if (event.key === "Enter") router.push("/history"); }} /><span>Press enter to view your newspaper library</span><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="Close search"><X size={17} /></button></div></motion.div>}
        <motion.main key={pathname} className="workspace-content" initial={reduceMotion ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduceMotion ? 0 : 0.32, ease: [0.22, 1, 0.36, 1] }}>
          {children}
        </motion.main>
        <footer className="workspace-footer"><span>BHARAT VOICE</span><span>News without language barriers <span className="footer-heart">♥</span></span><span>Private by design</span></footer>
      </div>
    </div>
  );
}
