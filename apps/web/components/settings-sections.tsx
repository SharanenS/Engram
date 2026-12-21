"use client";
import { Activity, Building2, ShieldCheck, UserRound } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

const sections = [
  { key: "account", label: "Account", Icon: UserRound },
  { key: "workspace", label: "Workspace", Icon: Building2 },
  { key: "security", label: "Security", Icon: ShieldCheck },
  { key: "usage", label: "AI usage", Icon: Activity },
] as const;
type Section = (typeof sections)[number]["key"];

export function SettingsSections({
  account,
  workspace,
  security,
  usage,
}: Record<Section, ReactNode>) {
  const [horizontal, setHorizontal] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 1023px)");
    const update = () => setHorizontal(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const [active, setActive] = useState<Section>("account");
  const [visited, setVisited] = useState<Section[]>(["account"]);
  const buttons = useRef<Partial<Record<Section, HTMLButtonElement | null>>>(
    {},
  );
  const content = { account, workspace, security, usage };
  function choose(key: Section) {
    setActive(key);
    setVisited((current) =>
      current.includes(key) ? current : [...current, key],
    );
  }
  return (
    <div className="settings-layout settings-paged">
      <div
        className="settings-navigation"
        role="tablist"
        aria-label="Settings sections"
        aria-orientation={horizontal ? "horizontal" : "vertical"}
      >
        {sections.map(({ key, label, Icon }, index) => (
          <button
            type="button"
            role="tab"
            key={key}
            id={`settings-tab-${key}`}
            aria-selected={active === key}
            aria-controls={`settings-panel-${key}`}
            tabIndex={active === key ? 0 : -1}
            ref={(node) => {
              buttons.current[key] = node;
            }}
            onClick={() => choose(key)}
            onKeyDown={(event) => {
              let next = index;
              if (["ArrowDown", "ArrowRight"].includes(event.key))
                next = (index + 1) % sections.length;
              else if (["ArrowUp", "ArrowLeft"].includes(event.key))
                next = (index - 1 + sections.length) % sections.length;
              else if (event.key === "Home") next = 0;
              else if (event.key === "End") next = sections.length - 1;
              else return;
              event.preventDefault();
              const key = sections[next].key;
              choose(key);
              buttons.current[key]?.focus();
            }}
          >
            <Icon size={17} />
            {label}
          </button>
        ))}
      </div>
      <div className="settings-selected-content">
        {sections.map(({ key }) => (
          <div
            key={key}
            role="tabpanel"
            id={`settings-panel-${key}`}
            aria-labelledby={`settings-tab-${key}`}
            hidden={active !== key}
            className="settings-tab-panel"
          >
            {visited.includes(key) ? content[key] : null}
          </div>
        ))}
      </div>
    </div>
  );
}
