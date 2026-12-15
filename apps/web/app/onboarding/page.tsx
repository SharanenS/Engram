import Link from "next/link";
import { SignOut, WorkspaceForm } from "../../components/workspace-form";
import { JoinForm } from "../../components/workspace-settings";
import { loadContext } from "../../lib/context";
export default async function Onboarding() {
  const context = await loadContext();
  return (
    <main className="onboarding">
      <Link className="wordmark" href="/app">
        engram<span>.</span>
      </Link>
      <p className="eyebrow">A SHARED SPACE FOR WHAT MATTERS</p>
      <h1>Where will your knowledge live?</h1>
      <p className="muted">
        Create a workspace for your team, or join one with an invitation.
      </p>
      <div className="two-columns">
        <section className="panel">
          <h2>Create a workspace</h2>
          <p className="muted">
            You’ll be its owner. Invite colleagues when you’re ready.
          </p>
          <WorkspaceForm action="create" label="Create workspace">
            <label>
              Workspace name
              <input
                name="name"
                required
                minLength={2}
                maxLength={80}
                placeholder="e.g. Acme Engineering"
              />
            </label>
          </WorkspaceForm>
          <Link className="small-link" href="/app">
            Continue to your workspace →
          </Link>
        </section>
        <section className="panel">
          <h2>Join your team</h2>
          <p className="muted">
            Use the same verified email address your invitation was sent to.
          </p>
          <JoinForm />
        </section>
      </div>
      <p className="muted">
        Sources can be added later. An empty workspace contains no shared
        knowledge yet.
      </p>
      {context.workspaces.length > 0 && (
        <Link href="/app">Back to workspace</Link>
      )}
      <SignOut />
    </main>
  );
}

export const dynamic = "force-dynamic";
