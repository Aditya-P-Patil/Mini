"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  FileText,
  LayoutDashboard,
  Loader2,
  Menu,
  MessageSquare,
  Search,
  Settings2,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

const groups = [
  {
    label: "Workspace",
    links: [
      { href: "/", label: "Overview", icon: LayoutDashboard },
      { href: "/documents", label: "Documents", icon: FileText },
    ],
  },
  {
    label: "Research",
    links: [
      { href: "/research", label: "Research chat", icon: MessageSquare },
      { href: "/analysis", label: "Financial analysis", icon: BarChart3 },
      { href: "/history", label: "Conversation history", icon: Clock3 },
    ],
  },
];

const pageTitles = {
  "/": "Overview",
  "/documents": "Documents",
  "/research": "Research chat",
  "/analysis": "Financial analysis",
  "/history": "Conversation history",
  "/settings": "Settings",
};

export default function Shell({ children }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [mobileViewport, setMobileViewport] = useState(false);
  const [connection, setConnection] = useState("checking");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchData, setSearchData] = useState({ documents: [], conversations: [] });
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState("");

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 680px)");
    const updateViewport = () => setMobileViewport(media.matches);
    updateViewport();
    media.addEventListener("change", updateViewport);
    return () => media.removeEventListener("change", updateViewport);
  }, []);

  useEffect(() => {
    let active = true;
    const checkConnection = () => {
      api.health()
        .then((health) => {
          if (active) {
            setConnection(health.status === "healthy" ? "healthy" : "offline");
          }
        })
        .catch(() => {
          if (active) setConnection("offline");
        });
    };

    checkConnection();
    const interval = window.setInterval(checkConnection, 30_000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    const handleShortcut = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      } else if (event.key === "Escape") {
        setSearchOpen(false);
        setMobileOpen(false);
      }
    };

    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  useEffect(() => {
    if (!searchOpen) return undefined;
    let active = true;
    setSearchLoading(true);
    setSearchError("");

    Promise.allSettled([api.documents(), api.conversations()])
      .then(([documents, conversations]) => {
        if (!active) return;
        const failures = [];
        if (documents.status === "rejected") failures.push(documents.reason.message);
        if (conversations.status === "rejected") failures.push(conversations.reason.message);
        setSearchData({
          documents: documents.status === "fulfilled" ? documents.value : [],
          conversations: conversations.status === "fulfilled" ? conversations.value : [],
        });
        setSearchError(failures.join(" "));
      })
      .finally(() => {
        if (active) setSearchLoading(false);
      });

    return () => {
      active = false;
    };
  }, [searchOpen]);

  const query = searchQuery.trim().toLowerCase();
  const matchingDocuments = searchData.documents
    .filter((document) => !query || document.filename.toLowerCase().includes(query))
    .slice(0, 5);
  const matchingConversations = searchData.conversations
    .filter((item) => !query || `${item.title} ${item.question}`.toLowerCase().includes(query))
    .slice(0, 5);
  const title = pageTitles[pathname]
    || (pathname.startsWith("/documents/") ? "Document viewer" : "Workspace");

  function closeSearch() {
    setSearchOpen(false);
    setSearchQuery("");
  }

  return (
    <div className={`app-shell ${collapsed ? "sidebar-collapsed" : ""} ${mobileOpen ? "mobile-nav-open" : ""}`}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside
        className="sidebar"
        aria-label="Workspace navigation"
        aria-hidden={mobileViewport && !mobileOpen}
        inert={mobileViewport && !mobileOpen}
      >
        <div className="sidebar-brand">
          <div className="brand-mark" aria-hidden="true">F</div>
          <span>
            <strong>Folio<span className="accent">AI</span></strong>
            <small>Financial research</small>
          </span>
          <button
            className="mobile-close-button"
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
          >
            <X size={18} />
          </button>
        </div>
        <nav aria-label="Primary navigation">
          {groups.map((group) => (
            <div className="nav-group" key={group.label}>
              <div className="workspace-label">{group.label}</div>
              {group.links.map(({ href, label, icon: Icon }) => {
                const active = pathname === href
                  || (href !== "/" && pathname.startsWith(`${href}/`));
                return (
                  <Link
                    key={href}
                    href={href}
                    className={`nav-link ${active ? "active" : ""}`}
                    title={label}
                    aria-current={active ? "page" : undefined}
                  >
                    <Icon size={18} aria-hidden="true" />
                    <span>{label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="connection" role="status" aria-live="polite">
            {connection === "checking"
              ? <Loader2 className="spin" size={14} aria-hidden="true" />
              : <span className={`status-dot ${connection}`} aria-hidden="true" />}
            <span>{connection === "healthy" ? "API connected" : connection === "offline" ? "API offline" : "Connecting…"}</span>
          </div>
          <Link
            href="/settings"
            className={`nav-link ${pathname === "/settings" ? "active" : ""}`}
            aria-current={pathname === "/settings" ? "page" : undefined}
            title="Settings"
          >
            <Settings2 size={18} aria-hidden="true" />
            <span>Settings</span>
          </Link>
          <button
            className="collapse-button"
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
          >
            {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
            <span>{collapsed ? "Expand menu" : "Collapse menu"}</span>
          </button>
        </div>
      </aside>
      {mobileOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Dismiss navigation overlay"
        />
      )}
      <main className="main-content" id="main-content">
        <header className="topbar">
          <button
            className="mobile-menu-button"
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            aria-expanded={mobileOpen}
          >
            <Menu size={19} />
          </button>
          <div className="breadcrumb" aria-label="Current page">
            <span>Workspace</span>
            <ChevronRight size={14} aria-hidden="true" />
            <strong>{title}</strong>
          </div>
          <div className="topbar-actions">
            <button
              className="topbar-search"
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label="Search reports and saved research"
              aria-haspopup="dialog"
            >
              <Search size={16} aria-hidden="true" />
              <span>Search reports and saved research</span>
              <kbd>Ctrl K</kbd>
            </button>
            <div className="topbar-status" title={connection === "healthy" ? "Backend and database connected" : connection === "offline" ? "Backend unavailable" : "Checking backend"}>
              {connection === "checking"
                ? <Loader2 className="spin" size={15} aria-hidden="true" />
                : <span className={`status-dot ${connection}`} aria-hidden="true" />}
              <span>{connection === "healthy" ? "Connected" : connection === "offline" ? "Offline" : "Checking"}</span>
            </div>
          </div>
        </header>
        {children}
      </main>
      {searchOpen && (
        <div
          className="command-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeSearch();
          }}
        >
          <section className="command-dialog" role="dialog" aria-modal="true" aria-labelledby="search-dialog-title">
            <h2 className="sr-only" id="search-dialog-title">Search workspace</h2>
            <div className="command-input-row">
              <Search size={19} aria-hidden="true" />
              <input
                autoFocus
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search reports and saved research…"
                aria-label="Search reports and saved research"
              />
              <button className="icon-button" type="button" onClick={closeSearch} aria-label="Close search">
                <X size={18} />
              </button>
            </div>
            {searchError && <p className="command-error" role="alert">{searchError}</p>}
            <div className="command-results">
              {searchLoading ? (
                <div className="loading"><Loader2 className="spin" size={17} /> Searching your workspace…</div>
              ) : (
                <>
                  {matchingDocuments.length > 0 && (
                    <div className="command-group">
                      <h2>Documents</h2>
                      {matchingDocuments.map((document) => (
                        <Link className="command-result" href={`/documents/${document.id}`} key={document.id} onClick={closeSearch}>
                          <FileText size={17} aria-hidden="true" />
                          <span><strong>{document.filename}</strong><small>{document.page_count} pages · {document.ready ? "Ready for research" : "Processing needed"}</small></span>
                          <ChevronRight size={16} aria-hidden="true" />
                        </Link>
                      ))}
                    </div>
                  )}
                  {matchingConversations.length > 0 && (
                    <div className="command-group">
                      <h2>Saved research</h2>
                      {matchingConversations.map((item) => (
                        <Link className="command-result" href={`/research?conversation=${item.id}`} key={item.id} onClick={closeSearch}>
                          <MessageSquare size={17} aria-hidden="true" />
                          <span><strong>{item.title || item.question}</strong><small>{item.created_at ? new Date(item.created_at).toLocaleString() : "Saved conversation"}</small></span>
                          <ChevronRight size={16} aria-hidden="true" />
                        </Link>
                      ))}
                    </div>
                  )}
                  {!matchingDocuments.length && !matchingConversations.length && (
                    <div className="empty compact">
                      <Search size={21} />
                      <strong>{query ? "No matching results" : "Nothing to search yet"}</strong>
                      <p>{query ? "Try another report name or saved question." : "Upload a report or ask a question to get started."}</p>
                    </div>
                  )}
                </>
              )}
            </div>
            <div className="command-footer"><span>Navigate with a result to open it</span><button type="button" onClick={closeSearch}><Check size={14} /> Done</button></div>
          </section>
        </div>
      )}
    </div>
  );
}
