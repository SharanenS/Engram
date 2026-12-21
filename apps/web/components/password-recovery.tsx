"use client";
import { Check, KeyRound, LoaderCircle, Mail } from "lucide-react";
import { useState } from "react";
import { Button } from "./ui/button";

export function PasswordRecovery({ email }: { email: string }) {
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  return (
    <div className="password-recovery">
      <div className="settings-security-row">
        <span className="settings-row-icon">
          <KeyRound size={19} />
        </span>
        <div>
          <h3>Password recovery</h3>
          <p>
            Request a secure recovery link for <strong>{email}</strong>.
          </p>
        </div>
        <Button
          variant="secondary"
          disabled={busy}
          onClick={async () => {
            if (busy) return;
            setBusy(true);
            setSent(false);
            setError("");
            try {
              const response = await fetch("/api/auth/reset", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email }),
              });
              if (!response.ok) throw new Error();
              setSent(true);
            } catch {
              setError(
                "The recovery request could not be completed. Check your connection and try again.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? (
            <LoaderCircle size={14} className="loading-icon" />
          ) : (
            <Mail size={14} />
          )}
          {busy ? "Requesting…" : "Send recovery link"}
        </Button>
      </div>
      {sent && (
        <p className="settings-recovery-result" role="status">
          <Check size={14} />
          Request accepted. If this address is eligible, the email service will
          attempt delivery. Check your inbox and spam folder; delivery is not
          yet confirmed.
        </p>
      )}
      {error && (
        <p className="settings-recovery-result is-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
