import { Suspense } from "react";
import { SettingsLoading } from "../../../components/settings-loading";
import { SignOut, WorkspaceForm } from "../../../components/workspace-form";
import { InvitationForm } from "../../../components/workspace-settings";
import type { SettingsData, Workspace } from "../../../lib/context";
import { loadContext } from "../../../lib/context";
export default function Settings() {
  return (
    <div className="section-page settings-page">
      <SettingsHeading />
      <Suspense fallback={<SettingsLoading />}>
        <SettingsContent />
      </Suspense>
    </div>
  );
}

async function SettingsContent() {
  const context = await loadContext();
  const active = context.active;
  if (!active) return null;
  if (!context.settings)
    throw new Error(
      "Settings context unavailable. Check the migration and proxy configuration.",
    );
  const owner = active.owner_id === context.user.id;
  return (
    <>
      <section className="panel">
        <h2>Account & appearance</h2>
        <p className="muted">Signed in as {context.user.email}</p>
        <WorkspaceForm action="profile" label="Save preferences">
          <label>
            Display name
            <input
              name="display_name"
              maxLength={80}
              defaultValue={context.profile.display_name}
            />
          </label>
          <label>
            Theme
            <select name="theme" defaultValue={context.profile.theme}>
              <option value="dark">Dark</option>
              <option value="light">Light</option>
              <option value="system">System</option>
            </select>
          </label>
        </WorkspaceForm>
        <a href="/forgot-password">Reset password by email</a>
      </section>
      <WorkspacePeople active={active} owner={owner} data={context.settings} />
      <section className="panel">
        <h2>Privacy & sessions</h2>
        <p className="muted">
          Membership is checked on every request. Leaving a workspace removes
          access immediately. Signing out revokes this application session.
        </p>
        <SignOut all />
      </section>
      <section className="panel">
        <h2>Usage & notifications</h2>
        <p className="muted">
          No AI requests are made by this phase. Usage metrics and product
          notifications will appear with their respective features. Paid
          fallback remains disabled.
        </p>
      </section>
    </>
  );
}

function SettingsHeading() {
  return (
    <>
      <p className="eyebrow">MAKE IT YOURS</p>
      <h1>Settings</h1>
      <p className="muted">Your account, workspace and preferences.</p>
    </>
  );
}

function WorkspacePeople({
  active,
  owner,
  data,
}: {
  active: Workspace;
  owner: boolean;
  data: SettingsData;
}) {
  const { members, invitations } = data;
  return (
    <section className="panel">
      <h2>Workspace</h2>
      {owner ? (
        <WorkspaceForm
          action="rename"
          label="Rename workspace"
          initial={{ workspace_id: active.id }}
        >
          <label>
            Workspace name
            <input
              name="name"
              minLength={2}
              maxLength={80}
              defaultValue={active.name}
              required
            />
          </label>
        </WorkspaceForm>
      ) : (
        <p className="muted">{active.name} · Member</p>
      )}
      <h3>People</h3>
      <ul className="member-list">
        {members.map((m) => (
          <li key={m.user_id}>
            <span>
              {m.display_name || "Workspace member"}
              <small className="mono">{m.user_id.slice(0, 8)}</small>
            </span>
            {m.owner ? (
              <span className="badge">OWNER</span>
            ) : owner ? (
              <WorkspaceForm
                action="remove_member"
                label="Remove member"
                initial={{ workspace_id: active.id, user_id: m.user_id }}
              />
            ) : (
              <span className="badge">MEMBER</span>
            )}
          </li>
        ))}
      </ul>
      {owner ? (
        <>
          <h3>Invite a colleague</h3>
          <InvitationForm workspaceId={active.id} />
          <h3>Invitations</h3>
          {!invitations.length && (
            <p className="muted">No invitations created.</p>
          )}
          <ul className="member-list">
            {invitations.map((i) => (
              <li key={i.id}>
                <span>
                  {i.email}
                  <small>
                    {i.consumed_at
                      ? "Accepted"
                      : i.revoked_at
                        ? "Revoked"
                        : new Date(i.expires_at).getTime() < Date.now()
                          ? "Expired"
                          : "Pending"}
                  </small>
                </span>
                {!i.consumed_at && !i.revoked_at && (
                  <WorkspaceForm
                    action="revoke_invitation"
                    label="Revoke"
                    initial={{ workspace_id: active.id, invitation_id: i.id }}
                  />
                )}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <WorkspaceForm
          action="leave"
          label="Leave workspace"
          initial={{ workspace_id: active.id }}
        />
      )}
    </section>
  );
}
