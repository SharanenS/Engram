"use client";
import { Layers, LoaderCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { rag, ragFeedback } from "../lib/rag";
import { Button } from "./ui/button";

type IndexState = {
  chunks: number;
  indexed: number;
  paused: number;
  failed: number;
  pending: number;
};
export function DocumentIndexing({
  workspaceId,
  sourceId,
  canManage,
}: {
  workspaceId: string;
  sourceId: string;
  canManage: boolean;
}) {
  const [status, setStatus] = useState<IndexState | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const refresh = useCallback(async () => {
    try {
      const data = await rag("status", {
        workspace_id: workspaceId,
        source_id: sourceId,
      });
      setStatus(data.sources[0] || null);
    } catch (e) {
      setStatus(null);
      setMessage(e instanceof Error ? e.message : "Index status unavailable.");
    }
  }, [workspaceId, sourceId]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  useEffect(() => {
    if (!status?.pending && !status?.paused) return;
    const timer = setInterval(
      () => {
        if (document.visibilityState === "visible") void refresh();
      },
      status?.paused ? 30000 : 5000,
    );
    return () => clearInterval(timer);
  }, [status?.pending, status?.paused, refresh]);
  return (
    <section className="index-panel">
      <div>
        <Layers size={18} />
        <h3>Semantic search</h3>
      </div>
      <p className="muted">
        {status
          ? `${status.indexed} of ${status.chunks} chunks indexed${status.paused ? " · Quota paused" : status.failed ? " · Some chunks failed" : status.pending ? " · Processing" : ""}`
          : "Checking indexing status…"}
      </p>
      {canManage &&
        status &&
        (status.indexed < status.chunks || status.pending > 0) && (
          <>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={consent}
                disabled={busy || status.pending > 0}
                onChange={(e) => setConsent(e.target.checked)}
              />
              I approve sending this public, licensed or synthetic document to
              Gemini's free service. It contains no confidential information or
              credentials.
            </label>
            <Button
              variant="secondary"
              disabled={!consent || busy || status.pending > 0}
              onClick={async () => {
                setBusy(true);
                setMessage("");
                try {
                  const result = await rag("index", {
                    workspace_id: workspaceId,
                    source_id: sourceId,
                    development_data: true,
                  });
                  setMessage(
                    ragFeedback[result.state] ||
                      "Indexing queued. Keep the worker running.",
                  );
                  await refresh();
                } catch (e) {
                  setMessage(
                    e instanceof Error ? e.message : "Indexing unavailable.",
                  );
                } finally {
                  setBusy(false);
                }
              }}
            >
              {busy ? (
                <LoaderCircle size={16} className="loading-icon" />
              ) : (
                <Layers size={16} />
              )}
              Index for AI search
            </Button>
          </>
        )}
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
    </section>
  );
}
