type Location = Record<string, string | number>;

type PatchLine = {
  id: number;
  kind: "heading" | "add" | "remove" | "hunk" | "context";
  text: string;
};

export function pullRequestLines(text: string): PatchLine[] {
  let diff = false;
  const result: PatchLine[] = [];
  for (const [id, line] of text.split(/\r?\n/).entries()) {
    if (/^```diff\s*$/.test(line)) {
      diff = true;
      continue;
    }
    if (diff && /^```\s*$/.test(line)) {
      diff = false;
      continue;
    }
    const heading = !diff && line.match(/^#{1,6}\s+(.+)$/);
    const kind = heading
      ? "heading"
      : diff && line.startsWith("@@")
        ? "hunk"
        : diff && line.startsWith("+") && !line.startsWith("+++")
          ? "add"
          : diff && line.startsWith("-") && !line.startsWith("---")
            ? "remove"
            : "context";
    result.push({ id, kind, text: heading ? heading[1] : line });
  }
  return result;
}

export function sourcePassage(text: string, location: Location = {}): string {
  // Unwrap only our complete GitHub file snapshot. Keep stored evidence and
  // citations unchanged; partial chunks or other documents stay verbatim.
  if (location.kind !== "file") {
    const envelope = text.match(
      /^# GitHub (commit|issue|comment|review|pull): [^\n]+\n\nRepository: [^\n]+\nRevision: [^\n]+\n\n([\s\S]*)$/,
    );
    return envelope && envelope[1] === location.kind ? envelope[2] : text;
  }
  if (!text.startsWith("# GitHub file: ")) return text;
  const body = text.match(
    /^# GitHub file: [^\n]+\n\nRepository: [^\n]+\nRevision: [^\n]+\n\n```text\n([\s\S]*)\n```\s*$/,
  );
  return body ? body[1] : text;
}

export function sourcePreview(text: string, location: Location = {}): string {
  const passage = sourcePassage(text, location);
  const readable =
    location.kind === "pull"
      ? pullRequestLines(passage)
          .filter((line) => line.kind !== "hunk")
          .map((line) =>
            line.kind === "add"
              ? `Added: ${line.text.slice(1)}`
              : line.kind === "remove"
                ? `Removed: ${line.text.slice(1)}`
                : line.text,
          )
          .join("\n")
      : passage;
  const plain = readable
    .replace(/^\s*```[^\n]*$/gm, "")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/`([^`\n]+)`/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
  if (plain.length <= 360) return plain;
  const prefix = plain.slice(0, 361);
  const endings = [...prefix.matchAll(/[.!?](?=\s|$)/g)];
  const sentenceEnd = endings.at(-1)?.index;
  if (sentenceEnd !== undefined && sentenceEnd >= 120)
    return `${plain.slice(0, sentenceEnd + 1)} …`;
  const wordEnd = prefix.lastIndexOf(" ");
  return wordEnd > 0
    ? `${plain.slice(0, wordEnd).trimEnd()} …`
    : "Open the source to read this passage.";
}

export function sourceVersionLink(sourceId: string, versionId: string): string {
  return `/app/knowledge?source=${encodeURIComponent(sourceId)}&version=${encodeURIComponent(versionId)}`;
}
