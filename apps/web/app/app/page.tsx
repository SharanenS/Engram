import { ArrowUp, BookOpen, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { loadContext } from "../../lib/context";
export default async function Assistant() {
  const { active } = await loadContext();
  return (
    <div className="assistant">
      <div className="assistant-welcome">
        <span className="sparkle">
          <Sparkles size={27} />
        </span>
        <p className="eyebrow">INTELLIGENCE THROUGH EXPERIENCE</p>
        <h1>What will you connect today?</h1>
        <p className="muted">
          One place to understand what your team knows.
          <br />
          Your workspace, <strong>{active.name}</strong>, is ready.
        </p>
        <div className="suggestion-grid">
          <div>
            <BookOpen size={20} />
            <h2>Build your knowledge</h2>
            <p>
              Upload and inspect documents from Knowledge. AI indexing starts in
              Phase 04.
            </p>
          </div>
          <div>
            <ShieldCheck size={20} />
            <h2>Answers with evidence</h2>
            <p>
              The knowledge assistant arrives in Phase 04. No answers are
              generated yet.
            </p>
          </div>
        </div>
        <Link className="small-link" href="/app/settings">
          Invite your team or personalize your workspace →
        </Link>
      </div>
      <div className="composer">
        <textarea
          disabled
          aria-label="Message composer — available after retrieval is implemented"
          placeholder="Ask your workspace…"
          rows={2}
        />
        <div>
          <span>Assistant not available yet</span>
          <button type="button" disabled aria-label="Send message unavailable">
            <ArrowUp size={18} />
          </button>
        </div>
      </div>
      <p className="fine composer-note">
        Your conversations will be private. Shared knowledge requires an
        explicit contribution.
      </p>
    </div>
  );
}
