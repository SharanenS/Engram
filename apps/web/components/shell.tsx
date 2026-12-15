"use client";
import {
  BookOpen,
  CircleHelp,
  Menu,
  MessageSquare,
  Network,
  Plug,
  Plus,
  Settings,
  ShieldAlert,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { Snapshot, Workspace } from "../lib/context";
import { NavigationFeedback } from "./navigation-feedback";
import { SignOut } from "./workspace-form";
import { WorkspaceSwitcher } from "./workspace-switcher";

const links = [
  ["/app", "AI Assistant", MessageSquare],
  ["/app/knowledge", "Knowledge", BookOpen],
  ["/app/graph", "Knowledge Graph", Network],
  ["/app/alerts", "Risk Alerts", ShieldAlert],
  ["/app/integrations", "Integrations", Plug],
  ["/app/settings", "Settings", Settings],
] as const;
export function Shell({
  snapshot,
  active,
  children,
}: {
  snapshot: Snapshot;
  active: Workspace;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const drawer = useRef<HTMLElement>(null);
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: light)");
    function apply() {
      document.documentElement.dataset.theme =
        snapshot.profile.theme === "system"
          ? media.matches
            ? "light"
            : "dark"
          : snapshot.profile.theme;
    }
    apply();
    media.addEventListener("change", apply);
    return () => {
      media.removeEventListener("change", apply);
    };
  }, [snapshot.profile.theme]);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const focusable = () =>
      Array.from(
        drawer.current?.querySelectorAll<HTMLElement>(
          'a,button,summary,select,input,[tabindex="0"]',
        ) || [],
      ).filter(
        (el) => el.offsetParent !== null && !el.hasAttribute("disabled"),
      );
    if (open) focusable()[0]?.focus();
    function handleEscape(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
      if (open && e.key === "Tab") {
        const elements = focusable();
        const first = elements[0],
          last = elements[elements.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    }
    window.addEventListener("keydown", handleEscape);
    return () => {
      window.removeEventListener("keydown", handleEscape);
      if (open) previous?.focus();
    };
  }, [open]);
  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      {open && (
        <button
          type="button"
          className="drawer-backdrop"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        ref={drawer}
        {...(open
          ? { role: "dialog" as const, "aria-modal": true as const }
          : {})}
        className={`sidebar ${open ? "is-open" : ""}`}
        aria-label="Main navigation"
      >
        <div className="sidebar-brand">
          <Link prefetch={false} className="wordmark" href="/app">
            engram<span>.</span>
          </Link>
          <button
            type="button"
            className="icon-button mobile-only"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >
            <X size={20} />
          </button>
        </div>
        <WorkspaceSwitcher active={active} workspaces={snapshot.workspaces} />
        <Link
          prefetch={false}
          href="/onboarding"
          className="new-workspace"
          title="Create or join a workspace"
        >
          <Plus size={16} />
          <span className="nav-label">Create or join workspace</span>
        </Link>
        <nav>
          {links.map(([href, label, Icon]) => (
            <Link
              prefetch={false}
              key={href}
              href={href}
              title={label}
              aria-current={pathname === href ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              <Icon size={19} />
              <span className="nav-label">{label}</span>
              <NavigationFeedback />
              {label === "Knowledge Graph" && (
                <span className="nav-label badge">BRAIN</span>
              )}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="privacy-note">
            <CircleHelp size={17} />
            <span className="nav-label">Your conversations stay private.</span>
          </div>
          <div className="account">
            <span className="account-avatar">
              {(snapshot.profile.display_name || snapshot.user.email)
                .slice(0, 1)
                .toUpperCase()}
            </span>
            <div className="nav-label">
              <strong>{snapshot.profile.display_name || "Your account"}</strong>
              <small>{snapshot.user.email}</small>
            </div>
          </div>
          <SignOut />
        </div>
      </aside>
      <div className="main-column">
        <header className="topbar">
          <button
            type="button"
            className="icon-button mobile-only"
            aria-label="Open navigation"
            aria-expanded={open}
            onClick={() => setOpen(true)}
          >
            <Menu size={21} />
          </button>
          <span>
            {links.find(([href]) => href === pathname)?.[1] || "Workspace"}
          </span>
          <span className="topbar-status">
            <span className="status-dot" />
            Private workspace
          </span>
        </header>
        <main id="main-content" className="app-content">
          {children}
        </main>
      </div>
    </div>
  );
}
