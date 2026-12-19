"use client";

import { SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { rag } from "../lib/rag";

export type RetrievalFilters = {
  source_ids: string[];
  kinds: string[];
  created_after?: string;
  created_before?: string;
};

export const emptyFilters: RetrievalFilters = { source_ids: [], kinds: [] };

export function RetrievalFilterPicker({
  workspaceId,
  value,
  onChange,
  disabled,
  embedded = false,
}: {
  workspaceId: string;
  value: RetrievalFilters;
  onChange: (filters: RetrievalFilters) => void;
  disabled: boolean;
  embedded?: boolean;
}) {
  const [sources, setSources] = useState<
    { source_id: string; name: string }[] | null
  >(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const count =
    value.source_ids.length +
    value.kinds.length +
    Number(!!value.created_after) +
    Number(!!value.created_before);
  return (
    <details
      className={`retrieval-filters${embedded ? " is-embedded" : ""}`}
      open={embedded ? true : undefined}
      onToggle={async (e) => {
        if (!e.currentTarget.open || sources !== null || loading) return;
        setLoading(true);
        try {
          const result = await rag("status", { workspace_id: workspaceId });
          setSources(result.sources);
        } catch {
          setSources([]);
          setError("Source choices unavailable. Check your session.");
        } finally {
          setLoading(false);
        }
      }}
    >
      <summary>
        <SlidersHorizontal size={15} />
        Scope & filters{count > 0 && <span className="badge">{count}</span>}
      </summary>
      <div className="retrieval-filter-panel">
        <div className="retrieval-filter-row">
          <label>
            File type
            <select
              value={value.kinds[0] || ""}
              disabled={disabled}
              onChange={(e) =>
                onChange({
                  ...value,
                  kinds: e.target.value ? [e.target.value] : [],
                })
              }
            >
              <option value="">All supported files</option>
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="md">Markdown</option>
              <option value="txt">Text</option>
            </select>
          </label>
          <label>
            Uploaded on or after
            <input
              type="date"
              disabled={disabled}
              value={value.created_after?.slice(0, 10) || ""}
              onChange={(e) =>
                onChange({
                  ...value,
                  created_after: e.target.value
                    ? `${e.target.value}T00:00:00Z`
                    : undefined,
                })
              }
            />
          </label>
          <label>
            Uploaded before
            <input
              type="date"
              disabled={disabled}
              value={value.created_before?.slice(0, 10) || ""}
              onChange={(e) =>
                onChange({
                  ...value,
                  created_before: e.target.value
                    ? `${e.target.value}T00:00:00Z`
                    : undefined,
                })
              }
            />
          </label>
        </div>
        <p className="fine">
          Upload dates use UTC and apply to the current document version.
        </p>
        <fieldset className="retrieval-source-options">
          <legend>
            Documents{" "}
            <span className="fine">
              — none selected means all accessible documents
            </span>
          </legend>
          {loading && <p className="fine">Loading accessible documents…</p>}
          {sources?.map((source) => (
            <label key={source.source_id}>
              <input
                type="checkbox"
                disabled={
                  disabled ||
                  (!value.source_ids.includes(source.source_id) &&
                    value.source_ids.length >= 20)
                }
                checked={value.source_ids.includes(source.source_id)}
                onChange={(e) =>
                  onChange({
                    ...value,
                    source_ids: e.target.checked
                      ? [...value.source_ids, source.source_id]
                      : value.source_ids.filter(
                          (id) => id !== source.source_id,
                        ),
                  })
                }
              />
              <span>{source.name}</span>
            </label>
          ))}
          {sources?.length === 0 && (
            <p className="fine">No document choices available.</p>
          )}
        </fieldset>
        {sources && sources.length >= 100 && (
          <p className="fine">
            Showing the first 100 accessible documents. Unselected scope still
            searches all accessible documents.
          </p>
        )}
        {error && (
          <p className="fine" role="status">
            {error}
          </p>
        )}
        <button
          type="button"
          className="button ghost"
          disabled={disabled || !count}
          onClick={() => onChange(emptyFilters)}
        >
          Clear filters
        </button>
      </div>
    </details>
  );
}
