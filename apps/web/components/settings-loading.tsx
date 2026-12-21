export function SettingsLoading() {
  return (
    <div
      className="settings-layout settings-loading"
      role="status"
      aria-label="Loading current settings"
    >
      <span className="sr-only">
        Checking your session and loading current settings.
      </span>
      <div className="settings-loading-navigation" aria-hidden="true">
        {[0, 1, 2, 3].map((item) => (
          <div key={item} className="settings-skeleton skeleton-input" />
        ))}
      </div>
      <div className="settings-stack" aria-hidden="true">
        {["Account & appearance"].map((title) => (
          <section key={title} className="settings-card">
            <header className="settings-card-heading">
              <div>
                <h2>{title}</h2>
                <div className="settings-skeleton skeleton-label" />
              </div>
            </header>
            <div className="settings-card-body">
              <div className="settings-skeleton skeleton-label" />
              <div className="settings-skeleton skeleton-input" />
              <div className="settings-skeleton skeleton-input" />
              <div className="settings-skeleton skeleton-button" />
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
