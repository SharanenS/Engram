"use client";
import { Gauge, Maximize2, Network, SlidersHorizontal, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  Component,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { graph } from "../lib/graph";
import { type GraphFact, graphData, sameGraphFacts } from "../lib/graph-model";
import { rag } from "../lib/rag";
import { GraphActionsDialog } from "./graph-actions-dialog";
import { Button } from "./ui/button";

const Scene2D = dynamic(() => import("./graph-scene-2d"), { ssr: false });
const Scene3D = dynamic(() => import("./graph-scene-3d"), { ssr: false });
class CanvasBoundary extends Component<
  { children: ReactNode; onFailure: () => void },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.onFailure();
  }
  render() {
    return this.state.failed ? (
      <p role="status">
        Renderer unavailable. The accessible list remains available.
      </p>
    ) : (
      this.props.children
    );
  }
}
type Snapshot = {
  state: string;
  facts: GraphFact[];
  next_cursor: string | null;
};
export function GraphExplorer({ workspaceId }: { workspaceId: string }) {
  const [facts, setFacts] = useState<GraphFact[]>([]);
  const [mode, setMode] = useState<"2d" | "3d" | "list">("2d");
  const [panel, setPanel] = useState<"sources" | "review" | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [review, setReview] = useState("");
  const [source, setSource] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [viewReset, setViewReset] = useState(0);
  const [paused, setPaused] = useState(false);
  const [inactive, setInactive] = useState(false);
  const [reduced, setReduced] = useState(false);
  const [performanceMode, setPerformanceMode] = useState(false);
  const [evidence, setEvidence] = useState("");
  const [size, setSize] = useState({ width: 800, height: 540 });
  const host = useRef<HTMLDivElement>(null);
  const sequence = useRef(0);
  const evidenceSequence = useRef(0);
  const [colors, setColors] = useState({
    background: "#111214",
    textColor: "#f1f1f2",
  });
  const current = useRef<GraphFact[]>([]);
  const measurementId = useRef(0);
  const meter = useRef({
    context: "",
    start: 0,
    frames: 0,
    last: 0,
    deltas: [] as number[],
  });
  const [sample, setSample] = useState<string>("");
  const onFrame = useCallback((frames = 1) => {
    if (meter.current.start) {
      const now = performance.now();
      meter.current.frames += frames;
      if (meter.current.last && meter.current.deltas.length < 3600)
        meter.current.deltas.push(now - meter.current.last);
      meter.current.last = now;
    }
  }, []);
  useEffect(() => {
    current.current = facts;
  }, [facts]);
  const load = useCallback(
    async (
      append = false,
      focus?: string,
      page?: string | null,
      background = false,
    ) => {
      const ticket = ++sequence.current;
      setBusy(true);
      if (!background) {
        evidenceSequence.current++;
        setEvidence("");
      }
      try {
        const result: Snapshot = await graph("explore", {
          workspace_id: workspaceId,
          question: focus ? "" : query.trim(),
          focus,
          cursor: page || undefined,
          known_fact_ids:
            append || background ? current.current.map((f) => f.id) : [],
        });
        if (ticket !== sequence.current) return;
        const next = result.facts.slice(0, 200);
        const unchanged = sameGraphFacts(current.current, next);
        if (!unchanged) {
          evidenceSequence.current++;
          setEvidence("");
          current.current = next;
          setFacts(next);
        }
        if (!background) setCursor(focus ? null : result.next_cursor);
        setNotice(
          result.state === "ready"
            ? "Live canonical evidence · projection checked"
            : result.state === "graph_unavailable"
              ? "Graph service unavailable. Showing authorized source facts; synchronization could not be checked."
              : "Graph reads are disabled. Showing authorized canonical facts.",
        );
        if (!append && !background) setSelected(null);
      } catch (error) {
        if (ticket !== sequence.current) return;
        setFacts([]);
        setSelected(null);
        setCursor(null);
        setNotice(
          error instanceof Error
            ? error.message
            : "Graph unavailable. Refresh to recheck access.",
        );
      } finally {
        if (ticket === sequence.current) setBusy(false);
      }
    },
    [workspaceId, query],
  );
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  }, [load]);
  useEffect(() => {
    void loadRef.current();
    const refresh = () => {
      if (!document.hidden)
        void loadRef.current(false, undefined, undefined, true);
    };
    window.addEventListener("focus", refresh);
    const timer = setInterval(refresh, 60000);
    return () => {
      sequence.current++;
      window.removeEventListener("focus", refresh);
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener("change", update);
    const visibility = () => {
      setInactive(document.hidden);
      meter.current.start = 0;
      setSample((value) =>
        value.startsWith("Measuring")
          ? "Measurement interrupted while the graph was hidden."
          : value,
      );
    };
    document.addEventListener("visibilitychange", visibility);
    const observer = new IntersectionObserver((entries) => {
      setInactive(document.hidden || !entries[0]?.isIntersecting);
    });
    if (host.current) observer.observe(host.current);
    return () => {
      media.removeEventListener("change", update);
      document.removeEventListener("visibilitychange", visibility);
      observer.disconnect();
    };
  }, []);
  useEffect(() => {
    if (!host.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setSize({
        width: Math.max(240, entry.contentRect.width),
        height: Math.max(240, Math.round(entry.contentRect.height)),
      }),
    );
    observer.observe(host.current);
    return () => observer.disconnect();
  }, []);
  const visible = useMemo(
    () =>
      facts.filter(
        (f) =>
          (!kind || f.subject_kind === kind || f.object_kind === kind) &&
          (!review || f.review === review) &&
          (!source || f.source_id === source),
      ),
    [facts, kind, review, source],
  );
  const data = useMemo(() => graphData(visible), [visible]);
  useEffect(() => {
    if (selected && !data.nodes.some((node) => node.id === selected)) {
      evidenceSequence.current++;
      setSelected(null);
      setEvidence("");
    }
  }, [selected, data.nodes]);
  const node = data.nodes.find((n) => n.id === selected);
  const selectedFacts = visible.filter(
    (f) => f.subject === selected || f.object === selected,
  );
  const choose = (id: string) => {
    evidenceSequence.current++;
    setSelected(id);
    setEvidence("");
  };
  useEffect(() => {
    const update = () => {
      const style = getComputedStyle(document.documentElement);
      setColors({
        background: style.getPropertyValue("--bg").trim(),
        textColor: style.getPropertyValue("--text").trim(),
      });
    };
    update();
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    meter.current.start = 0;
    meter.current.context = JSON.stringify({
      mode,
      panel,
      ids: facts.map((f) => f.id),
      performanceMode,
      paused,
      reduced,
      selected,
      query,
      kind,
      review,
      source,
    });
    measurementId.current++;
    setSample((value) =>
      value.startsWith("Measuring")
        ? "Measurement interrupted by a view change; measure again when ready."
        : value,
    );
  }, [
    mode,
    panel,
    facts,
    performanceMode,
    paused,
    reduced,
    selected,
    query,
    kind,
    review,
    source,
  ]);
  const sceneProps = {
    viewReset,
    facts: visible,
    selected,
    query,
    paused: paused || inactive || Boolean(panel),
    reduced,
    performance: performanceMode,
    ...size,
    onSelect: choose,
    onFrame,
    ...colors,
    onUnavailable: () => {
      setMode("2d");
      setNotice(
        "3D context unavailable. Switched to 2D; accessible list is also available.",
      );
    },
  };
  return (
    <div className="brain-page brain-immersive brain-explorer">
      <header className="brain-heading">
        <div>
          <p className="eyebrow">YOUR SECOND BRAIN</p>
          <h1>Connected knowledge</h1>
          <p className="muted">
            Explore what your evidence connects. Every relationship has a
            source.
          </p>
        </div>
        <div className="brain-heading-actions">
          <Button variant="ghost" onClick={() => setPanel("sources")}>
            Choose a document
          </Button>
          <Button variant="secondary" onClick={() => setPanel("review")}>
            Review facts
          </Button>
        </div>
      </header>
      <div className="brain-toolbar">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void load();
          }}
        >
          <input
            aria-label="Search graph entities"
            placeholder="Find a system, decision, incident…"
            value={query}
            maxLength={120}
            onChange={(event) => setQuery(event.target.value)}
          />
          <Button disabled={busy}>Search</Button>
        </form>
        <fieldset className="brain-modes">
          <legend className="sr-only">Graph view</legend>
          {(["2d", "3d", "list"] as const).map((value) => (
            <Button
              key={value}
              variant={mode === value ? "secondary" : "ghost"}
              aria-pressed={mode === value}
              onClick={() => setMode(value)}
            >
              {value === "list" ? "Accessible list" : value.toUpperCase()}
            </Button>
          ))}
        </fieldset>
        <details className="brain-filter-menu">
          <summary>
            <SlidersHorizontal size={16} />
            Filters{kind || review || source ? " · active" : ""}
          </summary>
          <div>
            <select
              aria-label="Entity type"
              value={kind}
              onChange={(event) => setKind(event.target.value)}
            >
              <option value="">All types</option>
              {[
                ...new Set(
                  facts
                    .flatMap((f) => [f.subject_kind, f.object_kind])
                    .filter(Boolean),
                ),
              ].map((value) => (
                <option key={value} value={value || ""}>
                  {value}
                </option>
              ))}
            </select>
            <select
              aria-label="Review status"
              value={review}
              onChange={(event) => setReview(event.target.value)}
            >
              <option value="">All review states</option>
              <option value="VERIFIED">Human verified</option>
              <option value="UNREVIEWED">Unreviewed</option>
            </select>
            <select
              aria-label="Source"
              value={source}
              onChange={(event) => setSource(event.target.value)}
            >
              <option value="">All loaded sources</option>
              {[
                ...new Map(facts.map((f) => [f.source_id, f.name])).entries(),
              ].map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <Button
              variant="ghost"
              onClick={() => {
                setKind("");
                setReview("");
                setSource("");
              }}
            >
              Clear filters
            </Button>
          </div>
        </details>
      </div>
      <p className="fine brain-status" role="status">
        {busy ? "Rechecking source permissions…" : notice} · {data.nodes.length}{" "}
        loaded nodes · {data.links.length} evidence-backed links
      </p>
      <div className={`brain-layout ${!visible.length ? "is-empty" : ""}`}>
        <div className="brain-universe" ref={host}>
          {!visible.length && !busy ? (
            <div className="brain-empty">
              <span className="brain-empty-symbol">
                <Network size={30} />
              </span>
              <p className="eyebrow">EVIDENCE, CONNECTED</p>
              <h2>
                {query.trim() || facts.length
                  ? "No entities match this view"
                  : "No relationships to display yet"}
              </h2>
              <p>
                {query.trim() || facts.length
                  ? "Try another search, or clear the type, review and source filters."
                  : "Your documents can be in Knowledge without appearing here. This map shows extracted entities and relationships you can access."}
              </p>
              {!query.trim() && !facts.length && (
                <p className="brain-empty-next">
                  Open a document’s Graph connections section and choose Extract
                  knowledge. This needs your explicit AI consent and available
                  quota; GitHub sync does not run it.
                </p>
              )}
              <Button
                className="brain-empty-action"
                onClick={() => setPanel("sources")}
              >
                {facts.length || query.trim()
                  ? "Browse source documents"
                  : "Choose a document"}
              </Button>
            </div>
          ) : mode === "list" ? (
            <ul className="brain-node-list">
              {data.nodes.map((n) => (
                <li key={n.id}>
                  <button type="button" onClick={() => choose(n.id)}>
                    <span>{n.name}</span>
                    <small>
                      {n.kind} · {n.degree} loaded connections
                    </small>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <CanvasBoundary
              key={mode}
              onFailure={() => {
                setMode("list");
                setNotice(
                  "Rendering unavailable. Use the accessible list or try 2D.",
                );
              }}
            >
              <div
                role="img"
                aria-label={`${mode.toUpperCase()} knowledge graph. Use the accessible list for keyboard navigation.`}
              >
                {mode === "3d" ? (
                  <Scene3D {...sceneProps} />
                ) : (
                  <Scene2D {...sceneProps} />
                )}
              </div>
            </CanvasBoundary>
          )}
          {node && mode !== "list" && (
            <div className="brain-selection-label">
              {node.name} · {node.kind}
            </div>
          )}
        </div>
        {(node || evidence) && (
          <aside className="brain-details" aria-label="Entity evidence">
            <button
              type="button"
              className="icon-button brain-inspector-close"
              aria-label="Close entity details"
              onClick={() => {
                evidenceSequence.current++;
                setSelected(null);
                setEvidence("");
              }}
            >
              <X size={17} />
            </button>
            {node ? (
              <>
                <p className="eyebrow">{node.kind}</p>
                <h2>{node.name}</h2>
                <p className="fine">
                  {node.degree} connections in the loaded view. Degree is not
                  confidence.
                </p>
                <Button
                  variant="secondary"
                  disabled={busy || facts.length >= 200}
                  onClick={() => void load(true, node.id)}
                >
                  Expand authorized neighbors
                </Button>
                <Link
                  className="brain-chat-link"
                  href="/app"
                  onClick={() =>
                    sessionStorage.setItem(
                      `engram.graph-draft:${workspaceId}`,
                      JSON.stringify({
                        question: `What should I know about ${node.name}?`,
                        source_ids: [
                          ...new Set(selectedFacts.map((f) => f.source_id)),
                        ],
                      }),
                    )
                  }
                >
                  Ask the assistant about this →
                </Link>
                {selectedFacts.map((f) => (
                  <article key={f.id} className="brain-evidence">
                    <p className="eyebrow">
                      {f.predicate || "ENTITY"} · {f.review}
                    </p>
                    <blockquote>{f.quote}</blockquote>
                    <p className="fine">
                      {f.name} · {f.origin} ·{" "}
                      {f.projected
                        ? "Projection current"
                        : "Projection not confirmed current"}
                    </p>
                    <Button
                      variant="ghost"
                      onClick={async () => {
                        const evidenceTicket = ++evidenceSequence.current;
                        setEvidence("");
                        try {
                          const rows = await rag("evidence", {
                            workspace_id: workspaceId,
                            references: [
                              {
                                version_id: f.version_id,
                                ordinal: f.ordinal,
                                sha256: f.sha256,
                              },
                            ],
                          });
                          if (evidenceTicket !== evidenceSequence.current)
                            return;
                          if (!rows.length) {
                            void load();
                            return;
                          }
                          setEvidence(
                            rows
                              .map((r: { text: string }) => r.text)
                              .join("\n\n"),
                          );
                        } catch {
                          if (evidenceTicket !== evidenceSequence.current)
                            return;
                          setFacts([]);
                          setSelected(null);
                          setNotice(
                            "Evidence access changed. Refresh the graph.",
                          );
                        }
                      }}
                    >
                      Inspect original evidence
                    </Button>
                  </article>
                ))}
              </>
            ) : (
              <>
                <p className="eyebrow">FOLLOW THE EVIDENCE</p>
                <h2>A map of what you know</h2>
                <p>
                  Select a node to inspect its source, review state and real
                  connections. Unreviewed extraction is not human verification.
                </p>
                <p className="fine">
                  Clusters group entity types. Same-named entities from
                  different sources remain separate until explicitly resolved.
                </p>
              </>
            )}
            {evidence && (
              <section className="brain-source">
                <h3>Current source context</h3>
                <p>{evidence}</p>
                <Button variant="ghost" onClick={() => setEvidence("")}>
                  Close context
                </Button>
              </section>
            )}
          </aside>
        )}
      </div>
      <GraphActionsDialog
        workspaceId={workspaceId}
        panel={panel}
        onClose={() => {
          setPanel(null);
          void load(false, undefined, undefined, true);
        }}
      />
      <footer className="brain-footer">
        <Button variant="ghost" disabled={busy} onClick={() => void load()}>
          Refresh permissions
        </Button>
        <Button
          variant="secondary"
          disabled={busy || !cursor || facts.length >= 200}
          onClick={() => void load(true, undefined, cursor)}
        >
          Load more · maximum 200 facts
        </Button>
        <div className="brain-view-tools">
          <Button
            variant="ghost"
            disabled={mode === "list" || !data.nodes.length}
            onClick={() => setViewReset((value) => value + 1)}
          >
            <Maximize2 size={14} />
            Fit view
          </Button>
          <Button
            variant="ghost"
            disabled={mode === "list" || !data.nodes.length}
            onClick={() => setPaused((value) => !value)}
            aria-pressed={paused}
          >
            {paused ? "Resume motion" : "Pause motion"}
          </Button>
          <label>
            <input
              type="checkbox"
              checked={performanceMode}
              onChange={(event) => setPerformanceMode(event.target.checked)}
            />
            Performance mode
          </label>
        </div>
        <Button
          variant="secondary"
          className="brain-measure"
          disabled={
            !data.nodes.length ||
            paused ||
            inactive ||
            busy ||
            mode === "list" ||
            Boolean(meter.current.start)
          }
          onClick={() => {
            const ticket = ++measurementId.current;
            meter.current = {
              ...meter.current,
              start: performance.now(),
              frames: 0,
              last: 0,
              deltas: [],
            };
            setSample("Measuring visible rendering for 20 seconds…");
            setTimeout(() => {
              const m = meter.current;
              if (!m.start || ticket !== measurementId.current) return;
              const elapsed = (performance.now() - m.start) / 1000;
              const sorted = [...m.deltas].sort((a, b) => a - b);
              const p95 =
                sorted[Math.max(0, Math.ceil(sorted.length * 0.95) - 1)] || 0;
              setSample(
                `${mode.toUpperCase()} · ${(m.frames / elapsed).toFixed(1)} observed render callbacks/s; p95 ${p95.toFixed(1)} ms callback interval · ${data.nodes.length} nodes · ${data.links.length} links. Browser/hardware-specific, not GPU timing.`,
              );
              meter.current.start = 0;
            }, 20000);
          }}
        >
          <Gauge size={14} />
          {sample.startsWith("Measuring") ? "Measuring…" : "Measure rendering"}
        </Button>
        <span className="brain-navigation-hint">
          {mode === "list"
            ? "Select an entity to inspect its source evidence"
            : reduced
              ? "Reduced motion enabled"
              : "Drag to explore · Scroll to zoom"}
        </span>
        <span className="fine brain-sample" role="status">
          {sample}
        </span>
      </footer>
    </div>
  );
}
