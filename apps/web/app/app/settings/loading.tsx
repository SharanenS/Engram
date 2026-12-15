import { SettingsLoading } from "../../../components/settings-loading";

export default function Loading() {
  return (
    <div className="section-page settings-page">
      <p className="eyebrow">MAKE IT YOURS</p>
      <h1>Settings</h1>
      <p className="muted">Your account, workspace and preferences.</p>
      <SettingsLoading />
    </div>
  );
}
