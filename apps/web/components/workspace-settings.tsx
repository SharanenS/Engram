"use client";
import { useEffect, useState } from "react";
import { Button } from "./ui/button";
import { WorkspaceForm } from "./workspace-form";

export function InvitationForm({ workspaceId }: { workspaceId: string }) {
  const [link, setLink] = useState("");
  const [delivery, setDelivery] = useState("");
  const [copied, setCopied] = useState(false);
  return (
    <>
      <WorkspaceForm
        action="invite"
        label="Invite colleague"
        initial={{ workspace_id: workspaceId }}
        onResult={(data) => {
          setLink(`${window.location.origin}/onboarding#invite=${data.token}`);
          setDelivery(String(data.delivery));
          setCopied(false);
        }}
      >
        <label>
          Invite by email
          <input
            type="email"
            name="email"
            required
            maxLength={254}
            placeholder="colleague@company.com"
          />
        </label>
      </WorkspaceForm>
      {link && (
        <div className="notice">
          <p role="status">
            {delivery === "accepted"
              ? "Invitation accepted by the email service. Ask your colleague to check their inbox and spam folder."
              : delivery === "unconfigured"
                ? "Invitation created. Email sending is not configured yet, so no email was sent. You can copy the link below."
                : "Invitation created, but email delivery could not be confirmed. You can copy this link instead; don't create another invitation just to retry."}{" "}
            The link expires in 48 hours and can be used once.
          </p>
          <label>
            Invitation link
            <input readOnly value={link} onFocus={(e) => e.target.select()} />
          </label>
          <Button
            type="button"
            variant="secondary"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(link);
                setCopied(true);
              } catch {
                setCopied(false);
              }
            }}
          >
            {copied ? "Copied" : "Copy invitation link"}
          </Button>
        </div>
      )}
    </>
  );
}
export function JoinForm() {
  const [token, setToken] = useState("");
  const [input, setInput] = useState("");
  useEffect(() => {
    const value = window.location.hash.startsWith("#invite=")
      ? window.location.hash.slice(8)
      : sessionStorage.getItem("engram-invite") || "";
    if (/^[A-Za-z0-9_-]{32,128}$/.test(value)) {
      setToken(value);
      setInput(value);
    }
  }, []);
  return (
    <WorkspaceForm
      action="accept"
      label="Join workspace"
      initial={{ token }}
      onResult={() => {
        sessionStorage.removeItem("engram-invite");
        window.location.assign("/app");
      }}
    >
      <label>
        Invitation link or token
        <input
          required
          name="unused"
          value={input}
          placeholder="Paste the invitation link"
          onChange={(e) => {
            const value = e.target.value;
            setInput(value);
            setToken(
              value.includes("#invite=") ? value.split("#invite=")[1] : value,
            );
          }}
        />
      </label>
    </WorkspaceForm>
  );
}
