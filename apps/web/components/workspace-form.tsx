"use client";
import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Button } from "./ui/button";

export function WorkspaceForm({
  action,
  label,
  children,
  initial = {},
  onResult,
}: {
  action: string;
  label: string;
  children?: React.ReactNode;
  initial?: Record<string, unknown>;
  onResult?: (data: Record<string, unknown>) => void;
}) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    try {
      const response = await fetch(`/api/workspace/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...initial, ...fields }),
      });
      const result = await response.json();
      if (!response.ok) setMessage(result.error);
      else if (onResult) {
        onResult(result.data);
        router.refresh();
      } else if (result.redirect) window.location.assign(result.redirect);
      else {
        setMessage("Saved.");
        router.refresh();
      }
    } catch {
      setMessage("Could not connect. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="workspace-form">
      {children}
      <Button type="submit" disabled={busy}>
        {busy ? "Please wait…" : label}
      </Button>
      <p role="status" className="muted" hidden={!message}>
        {message}
      </p>
    </form>
  );
}

export function SignOut({ all = false }: { all?: boolean }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <>
      <Button
        aria-label={all ? "Sign out all sessions" : "Sign out"}
        variant={all ? "destructive" : "ghost"}
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            const r = await fetch(
              `/api/auth/${all ? "revoke-all" : "logout"}`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: "{}",
              },
            );
            const data = await r.json();
            if (r.ok) window.location.assign(data.redirect);
            else setMessage(data.error);
          } catch {
            setMessage("Sign-out could not be confirmed. Please try again.");
          } finally {
            setBusy(false);
          }
        }}
      >
        <LogOut size={16} />
        <span className="nav-label">
          {busy ? "Signing out…" : all ? "Sign out all sessions" : "Sign out"}
        </span>
      </Button>
      <p role="alert" hidden={!message}>
        {message}
      </p>
    </>
  );
}
