"use client";
import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { callbackMessages } from "../lib/auth-feedback";
import { Button } from "./ui/button";

export type AuthMode = "login" | "register" | "reset" | "resend" | "password";
const copy = {
  login: ["Welcome back", "Sign in to your organizational memory.", "Sign in"],
  register: [
    "Create your account",
    "Start connecting knowledge, one workspace at a time.",
    "Create account",
  ],
  reset: [
    "Forgot your password?",
    "We’ll send a recovery link if your account is eligible.",
    "Send recovery link",
  ],
  resend: [
    "Verify your email",
    "Open the link in your inbox to finish creating your account.",
    "Resend verification",
  ],
  password: [
    "Choose a new password",
    "Use at least 12 characters. You’ll sign in again after saving.",
    "Save password",
  ],
};
export function AuthForm({
  mode,
  configured,
}: {
  mode: AuthMode;
  configured: boolean;
}) {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<{ email: string; password: string }>();
  const [notice, setNotice] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const callbackError = query.get("error") || "";
    if (callbackMessages[callbackError]) {
      setFailed(
        callbackError === "configuration" || callbackError === "connection",
      );
      setNotice(callbackMessages[callbackError]);
    }
    if (query.get("updated") === "1")
      setNotice("Password updated. Sign in with your new password.");
    const token = window.location.hash.startsWith("#invite=")
      ? window.location.hash.slice(8)
      : "";
    if (/^[A-Za-z0-9_-]{32,128}$/.test(token))
      sessionStorage.setItem("engram-invite", token);
  }, []);
  async function submit(value: { email: string; password: string }) {
    setNotice("");
    setFailed(false);
    try {
      const response = await fetch(`/api/auth/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(value),
      });
      const result = await response.json();
      if (!response.ok) {
        setFailed(true);
        setNotice(result.error || "Request failed.");
        return;
      }
      if (result.redirect) {
        const pending = sessionStorage.getItem("engram-invite");
        window.location.assign(
          mode === "login" && pending
            ? `/onboarding#invite=${encodeURIComponent(pending)}`
            : result.redirect,
        );
      } else setNotice(result.message);
    } catch {
      setFailed(true);
      setNotice("Could not connect. Check your connection and try again.");
    }
  }
  const [title, description, label] = copy[mode];
  return (
    <div className="auth-screen">
      <aside className="auth-story">
        <Link className="wordmark" href="/">
          engram<span>.</span>
        </Link>
        <div>
          <p className="eyebrow">YOUR TEAM’S COLLECTIVE INTELLIGENCE</p>
          <h1>
            Good decisions
            <br />
            begin with
            <br />
            <span>remembering.</span>
          </h1>
          <p>
            Connect what your team knows.
            <br />
            Understand what matters next.
          </p>
        </div>
        <p className="auth-foot">
          <ShieldCheck size={16} /> Private workspaces. Evidence before answers.
        </p>
      </aside>
      <main className="auth-main">
        <div className="auth-card">
          <Link className="wordmark mobile-brand" href="/">
            engram.
          </Link>
          <h2>{title}</h2>
          <p className="muted">{description}</p>
          {!configured && (
            <p className="notice">
              Authentication setup is not configured yet. No sign-in request
              will be sent.
            </p>
          )}
          <form onSubmit={handleSubmit(submit)}>
            {mode !== "password" && (
              <label>
                Email address
                <input
                  type="email"
                  autoComplete="email"
                  placeholder="you@company.com"
                  maxLength={254}
                  {...register("email", { required: true })}
                />
              </label>
            )}
            {["login", "register", "password"].includes(mode) && (
              <label>
                Password
                <input
                  type="password"
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  minLength={mode === "login" ? 1 : 12}
                  maxLength={128}
                  placeholder={
                    mode === "login"
                      ? "Your password"
                      : "At least 12 characters"
                  }
                  {...register("password", { required: true })}
                />
              </label>
            )}
            {mode === "login" && (
              <Link className="small-link" href="/forgot-password">
                Forgot password?
              </Link>
            )}
            <Button type="submit" disabled={isSubmitting || !configured}>
              {isSubmitting ? "Please wait…" : label}
              <ArrowRight size={16} />
            </Button>
            <p
              role={failed ? "alert" : "status"}
              className={failed ? "notice error" : "notice"}
              hidden={!notice}
            >
              {notice}
            </p>
          </form>
          <div className="auth-links">
            {mode === "login" ? (
              <>
                <p>
                  New to Engram? <Link href="/register">Create an account</Link>
                </p>
                <Link href="/verify-email">Need to verify your email?</Link>
              </>
            ) : (
              <Link href="/login">Back to sign in</Link>
            )}
          </div>
          <p className="fine">Intelligence through experience.</p>
        </div>
      </main>
    </div>
  );
}
