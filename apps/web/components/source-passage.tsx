import { pullRequestLines, sourcePassage } from "../lib/source-preview";

export function SourcePassageView({
  text,
  location,
}: {
  text: string;
  location: Record<string, string | number>;
}) {
  const passage = sourcePassage(text, location);
  if (location.kind !== "pull") return <pre>{passage}</pre>;
  const lines = pullRequestLines(passage);
  return (
    <div className="source-patch">
      {lines.some((line) => ["add", "remove", "hunk"].includes(line.kind)) && (
        <p className="source-patch-legend">Changes · + Added · − Removed</p>
      )}
      {lines.map((line) =>
        line.kind === "heading" ? (
          <h3 key={line.id}>{line.text}</h3>
        ) : (
          <div
            key={line.id}
            className={`source-patch-line source-patch-${line.kind}`}
          >
            {line.text || "\u00a0"}
          </div>
        ),
      )}
    </div>
  );
}
