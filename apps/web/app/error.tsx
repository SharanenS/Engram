"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="onboarding">
      <h1>We couldn’t open this page.</h1>
      <p className="muted">
        Check your connection and sign-in session. Workspace access may have
        changed.
      </p>
      <button type="button" className="button primary" onClick={reset}>
        Try again
      </button>
      <a href="/login">Back to sign in</a>
    </main>
  );
}
