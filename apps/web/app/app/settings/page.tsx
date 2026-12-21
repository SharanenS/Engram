import {
  Activity,
  Building2,
  ChevronDown,
  Monitor,
  Moon,
  ShieldCheck,
  Sun,
  UserRound,
  Users,
} from "lucide-react";
import { Suspense } from "react";
import { AIUsage } from "../../../components/ai-usage";
import { PasswordRecovery } from "../../../components/password-recovery";
import { SettingsLoading } from "../../../components/settings-loading";
import { SettingsSections } from "../../../components/settings-sections";
import { SignOut, WorkspaceForm } from "../../../components/workspace-form";
import { InvitationForm } from "../../../components/workspace-settings";
import type { SettingsData, Workspace } from "../../../lib/context";
import { loadContext } from "../../../lib/context";
export default function Settings() {
  return (
    <div className="section-page settings-page settings-workspace">
      <header className="settings-page-heading">
        <div>
          <p className="eyebrow">YOUR WORKSPACE, YOUR PREFERENCES</p>
          <h1>Settings</h1>
          <p className="muted">
            Manage your profile, people and account security.
          </p>
        </div>
      </header>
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
    <SettingsSections
      key={active.id}
      account={
        <section id="settings-account" className="settings-card">
          <header className="settings-card-heading">
            <span>
              <UserRound size={19} />
            </span>
            <div>
              <h2>Account & appearance</h2>
              <p>Your identity and the way Engram looks.</p>
            </div>
          </header>
          <div className="settings-card-body">
            <div className="settings-identity">
              <span className="settings-avatar">
                {(context.profile.display_name || context.user.email)
                  .slice(0, 1)
                  .toUpperCase()}
              </span>
              <div>
                <strong>
                  {context.profile.display_name || "Your account"}
                </strong>
                <span>{context.user.email}</span>
              </div>
              <span className="settings-scope-tag">Personal</span>
            </div>
            <WorkspaceForm action="profile" label="Save preferences">
              <label>
                Display name
                <input
                  name="display_name"
                  maxLength={80}
                  defaultValue={context.profile.display_name}
                  placeholder="Your name"
                />
              </label>
              <fieldset className="theme-preferences">
                <legend>Appearance</legend>
                <p>Choose a theme. Changes apply when you save.</p>
                <div>
                  {[
                    { value: "dark", label: "Dark", Icon: Moon },
                    { value: "light", label: "Light", Icon: Sun },
                    { value: "system", label: "System", Icon: Monitor },
                  ].map(({ value, label, Icon }) => (
                    <label key={value}>
                      <input
                        type="radio"
                        name="theme"
                        value={value}
                        defaultChecked={context.profile.theme === value}
                      />
                      <Icon size={19} />
                      <span>{label}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </WorkspaceForm>
          </div>
        </section>
      }
      workspace={
        <WorkspacePeople
          active={active}
          owner={owner}
          data={context.settings}
        />
      }
      security={
        <section id="settings-security" className="settings-card">
          <header className="settings-card-heading">
            <span>
              <ShieldCheck size={19} />
            </span>
            <div>
              <h2>Security & sessions</h2>
              <p>Recovery options and access to your account.</p>
            </div>
          </header>
          <div className="settings-card-body">
            <PasswordRecovery email={context.user.email} />
            <div className="settings-security-row">
              <span className="settings-row-icon">
                <Monitor size={19} />
              </span>
              <div>
                <h3>Sign out everywhere</h3>
                <p>
                  Revoke your application sessions. You will need to sign in
                  again.
                </p>
              </div>
              <SignOut all />
            </div>
            <p className="settings-privacy-note">
              <ShieldCheck size={13} />
              Workspace membership and source permissions are checked on every
              protected request.
            </p>
          </div>
        </section>
      }
      usage={
        <section id="settings-usage" className="settings-card">
          <header className="settings-card-heading">
            <span>
              <Activity size={19} />
            </span>
            <div>
              <h2>AI usage</h2>
              <p>
                Reservations and provider-reported usage for this workspace.
              </p>
            </div>
            <span className="settings-scope-tag">Workspace</span>
          </header>
          <div className="settings-card-body settings-usage">
            <AIUsage workspaceId={active.id} />
          </div>
        </section>
      }
    />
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
    <section id="settings-workspace" className="settings-card">
      <header className="settings-card-heading">
        <span>
          <Building2 size={19} />
        </span>
        <div>
          <h2>Workspace & people</h2>
          <p>Shared space, membership and invitations.</p>
        </div>
        <span className="settings-scope-tag">{owner ? "Owner" : "Member"}</span>
      </header>
      <div className="settings-card-body">
        {owner ? (
          <WorkspaceForm
            action="rename"
            label="Save workspace name"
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
          <div className="settings-workspace-name">
            <Building2 size={17} />
            <strong>{active.name}</strong>
          </div>
        )}
        <div className="settings-section-label">
          <h3>
            <Users size={15} />
            People
          </h3>
          <span>
            {members.length} {members.length === 1 ? "member" : "members"}
          </span>
        </div>
        <ul className="member-list settings-member-list">
          {members.map((m) => (
            <li key={m.user_id}>
              <span className="settings-person-avatar">
                {(m.display_name || "M").slice(0, 1).toUpperCase()}
              </span>
              <span className="settings-member-name">
                <strong>{m.display_name || "Workspace member"}</strong>
                <small>
                  {m.owner ? "Workspace owner" : "Member"} ·{" "}
                  {m.user_id.slice(0, 8)}
                </small>
              </span>
              {m.owner ? (
                <span className="settings-scope-tag">Owner</span>
              ) : owner ? (
                <WorkspaceForm
                  action="remove_member"
                  label="Remove"
                  initial={{ workspace_id: active.id, user_id: m.user_id }}
                />
              ) : (
                <span className="settings-scope-tag">Member</span>
              )}
            </li>
          ))}
        </ul>
        {owner ? (
          <>
            <div className="settings-invite-area">
              <h3>Invite a colleague</h3>
              <p>Invite someone using their verified account email.</p>
              <InvitationForm workspaceId={active.id} />
            </div>
            <details className="settings-invitations">
              <summary>
                Invitation history <span>{invitations.length}</span>
                <ChevronDown size={15} />
              </summary>
              {!invitations.length ? (
                <p className="fine">No invitations yet.</p>
              ) : (
                <ul className="member-list settings-member-list">
                  {invitations.map((i) => (
                    <li key={i.id}>
                      <span className="settings-member-name">
                        <strong>{i.email}</strong>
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
                          initial={{
                            workspace_id: active.id,
                            invitation_id: i.id,
                          }}
                        />
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </details>
          </>
        ) : (
          <div className="settings-leave-area">
            <div>
              <h3>Leave this workspace</h3>
              <p>Leaving removes your access to its shared sources.</p>
            </div>
            <WorkspaceForm
              action="leave"
              label="Leave workspace"
              initial={{ workspace_id: active.id }}
            />
          </div>
        )}
      </div>
    </section>
  );
}
