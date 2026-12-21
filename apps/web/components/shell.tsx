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
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 639px)");
    const update = () => {
      setMobile(media.matches);
      if (!media.matches) setOpen(false);
    };
    update();
    media.addEventListener("change", update);
    try {
      setCollapsed(localStorage.getItem("engram.sidebar-collapsed") === "true");
    } catch {}
    return () => media.removeEventListener("change", update);
  }, []);
  function toggleNavigation() {
    if (mobile) setOpen((value) => !value);
    else
      setCollapsed((value) => {
        try {
          localStorage.setItem("engram.sidebar-collapsed", String(!value));
        } catch {}
        return !value;
      });
  }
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
    <div
      className={`app-shell rail-shell ${collapsed ? "sidebar-collapsed" : ""} ${open ? "navigation-open" : ""} ${(mobile ? open : !collapsed) ? "sidebar-expanded" : ""}`}
    >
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
        id="workspace-navigation"
        {...(open
          ? { role: "dialog" as const, "aria-modal": true as const }
          : {})}
        className={`sidebar ${open ? "is-open" : ""}`}
        aria-label="Main navigation"
      >
        <div className="sidebar-brand">
          <button
            type="button"
            className="icon-button sidebar-toggle"
            aria-label={
              (mobile ? open : !collapsed)
                ? "Collapse sidebar"
                : "Expand sidebar"
            }
            title={
              (mobile ? open : !collapsed)
                ? "Collapse sidebar"
                : "Expand sidebar"
            }
            aria-controls="workspace-navigation"
            aria-expanded={mobile ? open : !collapsed}
            onClick={toggleNavigation}
          >
            <Menu size={21} />
          </button>
          <Link prefetch={false} className="wordmark" href="/app">
            engram<span>.</span>
          </Link>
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
              aria-label={label}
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
        <main id="main-content" className="app-content">
          {children}
        </main>
      </div>
    </div>
  );
}
