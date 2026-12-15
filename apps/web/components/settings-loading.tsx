export function SettingsLoading() {
  return (
    <div
      className="settings-loading"
      role="status"
      aria-label="Loading current settings"
    >
      <span className="sr-only">
        Checking your session and loading current settings.
      </span>
      <div className="panel settings-placeholder" aria-hidden="true">
        <h2>Account &amp; appearance</h2>
        <div className="settings-skeleton skeleton-label" />
        <div className="settings-skeleton skeleton-input" />
        <div className="settings-skeleton skeleton-label" />
        <div className="settings-skeleton skeleton-input" />
        <div className="settings-skeleton skeleton-button" />
      </div>
      <div className="panel settings-placeholder" aria-hidden="true">
        <h2>Workspace</h2>
        <p className="muted">Loading your workspace and permissions...</p>
        <div className="settings-skeleton skeleton-input" />
        <div className="settings-skeleton skeleton-input" />
      </div>
    </div>
  );
}
