"use client";
import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

// Reads saved connection state only. It never starts sync or contacts GitHub.
export function GitHubAccessNotice({
  workspaceId,
  owner,
}: {
  workspaceId: string;
  owner: boolean;
}) {
  const [blocked, setBlocked] = useState(false);
  useEffect(() => {
    if (!owner) return;
    const controller = new AbortController();
    let sequence = 0;
    const refresh = async () => {
      if (document.hidden) return;
      const current = ++sequence;
      try {
        const response = await fetch("/api/github/list", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ workspace_id: workspaceId }),
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Connection state unavailable");
        const value = await response.json();
        if (current === sequence && !controller.signal.aborted)
          setBlocked(
            value.repositories.some(
              (repo: { active: boolean; access_current: boolean }) =>
                repo.active && !repo.access_current,
            ),
          );
      } catch {
        if (current === sequence && !controller.signal.aborted)
          setBlocked(false);
      }
    };
    void refresh();
    window.addEventListener("focus", refresh);
    const timer = setInterval(refresh, 60000);
    return () => {
      controller.abort();
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [workspaceId, owner]);
  if (!owner || !blocked) return null;
  return (
    <div className="source-access-notice" role="status">
      <ShieldAlert size={18} />
      <div>
        <strong>GitHub access needs rechecking</strong>
        <p>
          Imported sources and related checks are hidden while repository access
          cannot be verified. Request a sync in Integrations, then refresh after
          it succeeds.
        </p>
      </div>
      <Link href="/app/integrations">Review connection →</Link>
    </div>
  );
}
