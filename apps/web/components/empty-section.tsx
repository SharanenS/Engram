import { BookOpen, Network, Plug, ShieldAlert } from "lucide-react";

const icons = {
  knowledge: BookOpen,
  graph: Network,
  alerts: ShieldAlert,
  integrations: Plug,
};
export function EmptySection({
  kind,
  title,
  description,
  phase,
}: {
  kind: keyof typeof icons;
  title: string;
  description: string;
  phase: string;
}) {
  const Icon = icons[kind];
  return (
    <div className="section-page">
      <p className="eyebrow">YOUR WORKSPACE</p>
      <h1>{title}</h1>
      <p className="muted">{description}</p>
      <div className="empty-state">
        <Icon size={34} />
        <h2>Nothing here yet</h2>
        <p>
          This feature is planned for {phase}. No data has been connected or
          generated.
        </p>
        <span className="badge">NOT AVAILABLE YET</span>
      </div>
    </div>
  );
}
