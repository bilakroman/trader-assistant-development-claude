import { useState } from 'react';
import { RunControl } from '../api/RunControl';
import { PageView } from '../domain/PageView';

interface RunPanelProps {
  readonly view: PageView;
  readonly control: RunControl;
}

export function RunPanel({ view, control }: RunPanelProps) {
  const [message, setMessage] = useState<string | null>(null);
  const run = view.run;

  const act = async (command: () => Promise<string | null>): Promise<void> => {
    setMessage(await command());
  };

  return (
    <section className="runs" aria-label="Run">
      <span
        className="run-state"
        data-testid="run-state"
        data-run-id={run?.runId}
        data-reason={run?.reason ?? undefined}
      >
        {run?.state ?? 'none'}
      </span>
      <button
        type="button"
        data-testid="run-start"
        disabled={!view.canStart()}
        onClick={() => {
          void act(() => control.start());
        }}
      >
        Start
      </button>
      <button
        type="button"
        data-testid="run-stop"
        disabled={!view.canStop()}
        onClick={() => {
          if (run !== null) {
            void act(() => control.stop(run.runId));
          }
        }}
      >
        Stop
      </button>
      {view.sections.run === 'error' && (
        <span className="error" data-testid="run-unavailable">
          Run status temporarily unavailable
        </span>
      )}
      {message !== null && (
        <span className="error" role="alert" data-testid="run-error">
          {message}
        </span>
      )}
    </section>
  );
}
