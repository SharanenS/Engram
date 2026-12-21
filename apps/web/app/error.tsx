"use client";
import { CircleAlert, RefreshCw } from "lucide-react";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="app-unavailable-screen">
      <section>
        <span className="knowledge-dialog-symbol">
          <CircleAlert size={26} />
        </span>
        <p className="eyebrow">VIEW UNAVAILABLE</p>
        <h1>This view is unavailable</h1>
        <p className="muted">
          Something prevented this view from loading. Try again. If it keeps
          happening, check the application service and your connection.
        </p>
        <div className="page-actions">
          <button type="button" className="button primary" onClick={reset}>
            <RefreshCw size={15} />
            Try again
          </button>
          <a className="button secondary" href="/login">
            Back to sign in
          </a>
        </div>
      </section>
    </main>
  );
}
