import { useState } from 'react';
import { ReplayControl } from '../api/ReplayControl';
import { PageView } from '../domain/PageView';

interface ReplayControlsProps {
  readonly view: PageView;
  readonly control: ReplayControl;
}

/** The pause button of a replay, the text of the paused state and the error of a failed request. */
export function ReplayControls({ view, control }: ReplayControlsProps) {
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const paused = view.isReplayPaused();

  // The button is locked while a request is open, so that two answers cannot cross.
  const toggle = async (): Promise<void> => {
    setPending(true);
    setMessage(await (paused ? control.resume() : control.pause()));
    setPending(false);
  };

  return (
    <>
      {view.canControlReplay() && (
        <button
          type="button"
          data-testid="replay-pause"
          disabled={pending}
          onClick={() => {
            void toggle();
          }}
        >
          {paused ? 'Resume' : 'Pause'}
        </button>
      )}
      {paused && (
        <span className="label" data-testid="replay-paused">
          Replay paused
        </span>
      )}
      {message !== null && (
        <span className="error" role="alert" data-testid="replay-error">
          {message}
        </span>
      )}
    </>
  );
}
