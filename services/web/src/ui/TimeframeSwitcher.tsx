import { Timeframe } from '../domain/Timeframe';

interface TimeframeSwitcherProps {
  readonly selected: Timeframe;
  readonly onSelect: (timeframe: Timeframe) => void;
}

export function TimeframeSwitcher({ selected, onSelect }: TimeframeSwitcherProps) {
  return (
    <div className="switcher" role="group" aria-label="Timeframe">
      {Timeframe.all().map((timeframe) => (
        <button
          key={timeframe.name}
          type="button"
          data-testid={`timeframe-${timeframe.name}`}
          aria-pressed={timeframe.equals(selected)}
          onClick={() => {
            onSelect(timeframe);
          }}
        >
          {timeframe.name}
        </button>
      ))}
    </div>
  );
}
