import { TimeframeMemory } from '../api/TimeframeMemory';
import { Workspace } from '../api/Workspace';
import { Timeframe } from '../domain/Timeframe';
import { ChartFactory } from './chart/ChartAdapter';
import { ChartPanel } from './ChartPanel';
import { ReplayControls } from './ReplayControls';
import { RunPanel } from './RunPanel';
import { TimeframeSwitcher } from './TimeframeSwitcher';
import { useFeedView } from './useFeedView';

interface WorkspaceScreenProps {
  readonly workspace: Workspace;
  readonly chartFactory: ChartFactory;
  readonly timeframes: TimeframeMemory;
  readonly timeZone: string;
  readonly onLogout: () => void;
  readonly onSessionEnded: () => void;
}

/** The page of a logged-in trader: chart, timeframe switcher, replay and run controls, status indicators. */
export function WorkspaceScreen(props: WorkspaceScreenProps) {
  const { workspace, chartFactory, timeframes, timeZone, onLogout, onSessionEnded } = props;
  const view = useFeedView(workspace.feed, onSessionEnded);
  const { snapshot, sections, freshness } = view;

  const select = (timeframe: Timeframe): void => {
    workspace.feed.selectTimeframe(timeframe);
    timeframes.remember(timeframe);
  };

  return (
    <main className="page">
      <header className="bar">
        <h1>Trader Assistant</h1>
        {snapshot.isSynthetic() && (
          <span className="label" data-testid="synthetic-label">
            Synthetic data
          </span>
        )}
        {view.source !== null && (
          <span
            className="label"
            data-testid="source-label"
            data-source={view.source.source}
            data-instrument={view.source.instrument}
          >
            {`${view.source.text} ${view.source.instrument}`}
          </span>
        )}
        {view.source?.isReplay() === true && (
          <span
            className="status"
            data-testid="replay-cursor"
            data-time={view.source.cursorTime ?? ''}
          >
            {`Replay position: ${view.source.cursorText() || 'not started'}`}
          </span>
        )}
        {view.source?.isFinished() === true && (
          <span className="label" data-testid="replay-finished">
            Replay finished
          </span>
        )}
        <ReplayControls view={view} control={workspace.replayControl} />
        <TimeframeSwitcher selected={view.timeframe} onSelect={select} />
        <span className={`status ${view.connection.label}`} data-testid="connection-status">
          {view.connection.label}
        </span>
        <span
          className={`status ${freshness.label}`}
          data-testid="data-freshness"
          data-age-seconds={freshness.ageSeconds}
        >
          {freshness.label}
        </span>
        <button type="button" data-testid="logout" onClick={onLogout}>
          Log out
        </button>
      </header>
      <RunPanel view={view} control={workspace.runControl} />
      {view.isDataUnavailable() && (
        <p className="banner" role="status" data-testid="data-unavailable">
          Market data is temporarily unavailable. Retrying.
        </p>
      )}
      {sections.markers === 'error' && (
        <p className="banner" role="status" data-testid="markers-unavailable">
          Markers temporarily unavailable
        </p>
      )}
      <ChartPanel snapshot={snapshot} timeframe={view.timeframe} chartFactory={chartFactory} />
      <footer className="foot">
        Time zone: <span data-testid="time-zone">{timeZone}</span>
      </footer>
      <span hidden data-testid="marker-times">
        {snapshot.markerTimes()}
      </span>
      <span hidden data-testid="marker-candle-times">
        {snapshot.markerCandleTimes()}
      </span>
      <span hidden data-testid="marker-types">
        {snapshot.markerTypes()}
      </span>
      <span hidden data-testid="marker-sides">
        {snapshot.markerSides()}
      </span>
      <span hidden data-testid="marker-colours">
        {snapshot.markerColours()}
      </span>
      <span hidden data-testid="marker-tooltips">
        {snapshot.markerTooltips()}
      </span>
      <span hidden data-testid="marker-labels">
        {snapshot.markerLabels()}
      </span>
      <span hidden data-testid="marker-texts">
        {snapshot.markerTexts()}
      </span>
      <span hidden data-testid="marker-timeframes">
        {snapshot.markerTimeframes()}
      </span>
      <span hidden data-testid="section-status-chart">
        {sections.chart}
      </span>
      <span hidden data-testid="section-status-run">
        {sections.run}
      </span>
      <span hidden data-testid="section-status-markers">
        {sections.markers}
      </span>
    </main>
  );
}
