interface ConfigurationErrorProps {
  readonly reason: string;
}

/** Shown instead of the page when the runtime configuration is missing or unusable. */
export function ConfigurationError({ reason }: ConfigurationErrorProps) {
  return (
    <main className="login">
      <h1>Trader Assistant</h1>
      <p className="banner" role="alert" data-testid="config-error">
        The page cannot start: {reason}. Check CHART_INSTRUMENT, UPDATE_INTERVAL_MS and
        FRESHNESS_FLOOR_MS of the web container.
      </p>
    </main>
  );
}
