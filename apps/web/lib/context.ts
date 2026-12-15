import "server-only";
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { configuration, supabase, workspace } from "./supabase";

export type Workspace = { id: string; name: string; owner_id: string };
export type Snapshot = {
  settings?: SettingsData;
  user: { id: string; email: string };
  profile: { display_name: string; theme: "dark" | "light" | "system" };
  workspaces: Workspace[];
};
export type SettingsData = {
  members: { user_id: string; display_name: string; owner: boolean }[];
  invitations: {
    id: string;
    email: string;
    consumed_at: string | null;
    revoked_at: string | null;
    expires_at: string;
  }[];
};
export const loadContext = cache(async () => {
  if (!configuration()) redirect("/login");
  const client = await supabase();
  const { data } = await client.auth.getSession();
  if (!data.session) redirect("/login");
  const selected = (await cookies()).get("engram-workspace")?.value;
  const settingsPage = (await headers()).get("x-engram-page") === "settings";
  const snapshot: Snapshot = await workspace(
    settingsPage ? "settings_context" : "snapshot",
    { workspace_id: selected },
  );
  // A cookie never grants membership. Resolve it only against live authorized rows.
  const active =
    snapshot.workspaces.find((w) => w.id === selected) ||
    snapshot.workspaces[0];
  return { ...snapshot, active };
});
