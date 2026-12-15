"use client";
import { useEffect, useState } from "react";
import { rag } from "../lib/rag";

type Usage = {
  model: string;
  requests: number;
  reserved_token_upper_bound: number;
  reported_input_tokens: number | null;
  reported_output_tokens: number | null;
  input_reporting_requests: number;
  output_reporting_requests: number;
};
export function AIUsage({ workspaceId }: { workspaceId: string }) {
  const [usage, setUsage] = useState<Usage[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    rag("usage", { workspace_id: workspaceId })
      .then((data) => {
        if (current) setUsage(data);
      })
      .catch(() => {
        if (current)
          setError("Usage is unavailable. Check the API and database setup.");
      });
    return () => {
      current = false;
    };
  }, [workspaceId]);
  return (
    <>
      <p className="muted">
        Today's workspace reservations (Pacific-time provider day). No paid
        fallback. Conservative reservations remain charged after uncertain
        outcomes.
      </p>
      {error ? (
        <p role="status" className="notice">
          {error}
        </p>
      ) : usage === null ? (
        <p className="fine">Loading usage…</p>
      ) : !usage.length ? (
        <p className="fine">No AI reservations recorded today.</p>
      ) : (
        usage.map((row) => (
          <div key={row.model} className="usage-model">
            <strong>{row.model}</strong>
            <p className="fine">
              {row.requests} requests reserved ·{" "}
              {row.reserved_token_upper_bound.toLocaleString()} token upper
              bound
            </p>
            <p className="fine">
              Reported input: {row.reported_input_tokens ?? "unavailable"} (
              {row.input_reporting_requests}/{row.requests} requests reported).
              Reported output: {row.reported_output_tokens ?? "unavailable"} (
              {row.output_reporting_requests}/{row.requests} requests reported).
            </p>
          </div>
        ))
      )}
      <p className="fine">
        Reservations are not measured token usage. Missing provider usage is
        unknown, never zero.
      </p>
    </>
  );
}
