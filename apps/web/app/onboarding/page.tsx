import {
  ArrowLeft,
  Building2,
  KeyRound,
  ShieldCheck,
  Users,
} from "lucide-react";
import Link from "next/link";
import { SignOut, WorkspaceForm } from "../../components/workspace-form";
import { JoinForm } from "../../components/workspace-settings";
import { loadContext } from "../../lib/context";
export default async function Onboarding() {
  const context = await loadContext();
  const hasWorkspace = context.workspaces.length > 0;
  return (
    <main className="onboarding-screen">
      <header className="onboarding-header">
        <Link className="wordmark" href={hasWorkspace ? "/app" : "/"}>
          engram<span>.</span>
        </Link>
        <div>
          {hasWorkspace && (
            <Link className="onboarding-back" href="/app">
              <ArrowLeft size={14} />
              Back to workspace
            </Link>
          )}
          <SignOut />
        </div>
      </header>
      <div className="onboarding-content">
        <header className="onboarding-intro">
          <span className="onboarding-intro-icon">
            <Building2 size={23} />
          </span>
          <p className="eyebrow">A SPACE FOR WHAT YOUR TEAM KNOWS</p>
          <h1>Make room for shared knowledge.</h1>
          <p>
            Create your own workspace or join your team. You can connect sources
            when you’re ready.
          </p>
        </header>
        <div className="onboarding-choices">
          <section className="onboarding-choice">
            <header>
              <span className="onboarding-choice-icon">
                <Building2 size={23} />
              </span>
              <span className="onboarding-choice-tag">START FRESH</span>
            </header>
            <h2>Create a workspace</h2>
            <p>You’ll be its owner and can invite colleagues later.</p>
            <WorkspaceForm action="create" label="Create workspace">
              <label>
                Workspace name
                <input
                  name="name"
                  required
                  minLength={2}
                  maxLength={80}
                  placeholder="e.g. Acme Engineering"
                  autoComplete="organization"
                />
              </label>
            </WorkspaceForm>
            <span className="onboarding-card-note">
              <ShieldCheck size={13} />
              You decide which sources to connect and share.
            </span>
          </section>
          <section className="onboarding-choice">
            <header>
              <span className="onboarding-choice-icon">
                <Users size={23} />
              </span>
              <span className="onboarding-choice-tag">JOIN YOUR TEAM</span>
            </header>
            <h2>Have an invitation?</h2>
            <p>Use the account email your invitation was sent to.</p>
            <JoinForm />
            <span className="onboarding-card-note">
              <KeyRound size={13} />
              Paste the invitation link or token from your team.
            </span>
          </section>
        </div>
      </div>
      <footer className="onboarding-footer">
        <span>
          <ShieldCheck size={13} />
          Sources are added only when you choose.
        </span>
        <span className="onboarding-account">
          Signed in as <strong>{context.user.email}</strong>
        </span>
      </footer>
    </main>
  );
}
export const dynamic = "force-dynamic";
