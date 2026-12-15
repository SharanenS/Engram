import { redirect } from "next/navigation";
import { Shell } from "../../components/shell";
import { loadContext } from "../../lib/context";
export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const context = await loadContext();
  if (!context.active) redirect("/onboarding");
  return (
    <Shell snapshot={context} active={context.active}>
      {children}
    </Shell>
  );
}

export const dynamic = "force-dynamic";
