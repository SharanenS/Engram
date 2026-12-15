import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { configuration, supabase, workspace } from "./supabase";

export type Workspace = { id: string; name: string; owner_id: string };
export type Snapshot = {
  user: { id: string; email: string };
  profile: { display_name: string; theme: "dark" | "light" | "system" };
  workspaces: Workspace[];
};
export const loadContext = cache(async () => {
  if (!configuration()) redirect("/login");
  const client = await supabase();
  const { data } = await client.auth.getSession();
  if (!data.session) redirect("/login");
  const snapshot: Snapshot = await workspace("snapshot");
  const selected = (await cookies()).get("engram-workspace")?.value;
  // A cookie never grants membership. Resolve it only against live authorized rows.
  const active =
    snapshot.workspaces.find((w) => w.id === selected) ||
    snapshot.workspaces[0];
  return { ...snapshot, active };
});
