"use client";
import { Check, ChevronDown, LoaderCircle } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { Workspace } from "../lib/context";

export function WorkspaceSwitcher({
  active,
  workspaces,
}: {
  active: Workspace;
  workspaces: Workspace[];
}) {
  const root = useRef<HTMLDetailsElement>(null);
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    function outside(event: PointerEvent) {
      if (root.current && !root.current.contains(event.target as Node))
        root.current.open = false;
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, []);
  async function select(workspace: Workspace) {
    if (busy) return;
    if (workspace.id === active.id) {
      if (root.current) root.current.open = false;
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/workspace/switch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workspace_id: workspace.id }),
      });
      if (!response.ok) throw new Error("Switch rejected");
      window.location.assign(window.location.pathname);
    } catch {
      setError("Couldn't switch workspace. Please try again.");
      setBusy(false);
    }
  }
  return (
    <div className="workspace-picker">
      <details
        ref={root}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null))
            event.currentTarget.open = false;
        }}
        onKeyDown={(event) => {
          const details = root.current;
          if (!details) return;
          if (event.key === "Escape") {
            event.preventDefault();
            details.open = false;
            details.querySelector("summary")?.focus();
          }
          if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
            event.preventDefault();
            details.open = true;
            const buttons = Array.from(
              details.querySelectorAll<HTMLButtonElement>(
                "button:not(:disabled)",
              ),
            );
            const current = buttons.indexOf(
              document.activeElement as HTMLButtonElement,
            );
            const index =
              event.key === "Home"
                ? 0
                : event.key === "End"
                  ? buttons.length - 1
                  : event.key === "ArrowDown"
                    ? (current + 1) % buttons.length
                    : current < 0
                      ? buttons.length - 1
                      : (current - 1 + buttons.length) % buttons.length;
            buttons[index]?.focus();
          }
        }}
      >
        <summary
          className="workspace-switch"
          aria-controls={id}
          aria-label={`Switch workspace. Current workspace: ${active.name}`}
        >
          <span className="workspace-avatar">
            {active.name.slice(0, 1).toUpperCase()}
          </span>
          <span className="nav-label workspace-title">
            <span className="fine">WORKSPACE</span>
            <strong title={active.name}>{active.name}</strong>
          </span>
          {busy ? (
            <LoaderCircle
              size={15}
              className="loading-icon"
              aria-label="Switching workspace"
            />
          ) : (
            <ChevronDown size={15} className="nav-label workspace-chevron" />
          )}
        </summary>
        <section
          id={id}
          className="workspace-popover"
          aria-label="Your workspaces"
          aria-busy={busy}
        >
          <p className="fine">YOUR WORKSPACES</p>
          <div className="workspace-options">
            {workspaces.map((workspace) => (
              <button
                type="button"
                key={workspace.id}
                disabled={busy}
                aria-current={workspace.id === active.id ? "true" : undefined}
                onClick={() => select(workspace)}
              >
                <span className="workspace-avatar">
                  {workspace.name.slice(0, 1).toUpperCase()}
                </span>
                <span className="workspace-option-name">{workspace.name}</span>
                {workspace.id === active.id && (
                  <Check size={16} aria-label="Current workspace" />
                )}
              </button>
            ))}
          </div>
          {busy && (
            <p role="status" className="fine">
              Switching workspace…
            </p>
          )}
          {error && (
            <p role="alert" className="notice error">
              {error}
            </p>
          )}
        </section>
      </details>
    </div>
  );
}
