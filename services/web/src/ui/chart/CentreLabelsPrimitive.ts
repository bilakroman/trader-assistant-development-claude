import {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  SeriesAttachedParameter,
  Time,
} from 'lightweight-charts';

const LINE_HEIGHT_RATIO = 1.2;

export interface CentreLabel {
  readonly time: Time;
  readonly price: number;
  readonly text: string;
  readonly colour: string;
}

type RenderingTarget = Parameters<IPrimitivePaneRenderer['draw']>[0];

/**
 * Draws labels centred on a price of their candle. Several labels of one candle are stacked around
 * the price of the first, one line each, so that none hides another.
 */
export class CentreLabelsPrimitive implements ISeriesPrimitive {
  private attachment: SeriesAttachedParameter | null = null;
  private labels: readonly CentreLabel[] = [];
  private readonly views: readonly IPrimitivePaneView[] = [
    {
      renderer: () => ({
        draw: (target: RenderingTarget) => {
          this.draw(target);
        },
      }),
    },
  ];

  attached(parameter: SeriesAttachedParameter): void {
    this.attachment = parameter;
  }

  detached(): void {
    this.attachment = null;
  }

  setLabels(labels: readonly CentreLabel[]): void {
    this.labels = labels;
    this.attachment?.requestUpdate();
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return this.views;
  }

  private draw(target: RenderingTarget): void {
    const attachment = this.attachment;
    if (attachment === null) {
      return;
    }
    const { chart, series } = attachment;
    const { fontSize, fontFamily } = chart.options().layout;
    target.useMediaCoordinateSpace(({ context }) => {
      context.save();
      context.font = `${String(fontSize)}px ${fontFamily}`;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      for (const stack of this.stacks()) {
        const [first] = stack;
        const x = first === undefined ? null : chart.timeScale().timeToCoordinate(first.time);
        const y = first === undefined ? null : series.priceToCoordinate(first.price);
        if (x === null || y === null) {
          continue;
        }
        stack.forEach((label, index) => {
          const offset = (index - (stack.length - 1) / 2) * fontSize * LINE_HEIGHT_RATIO;
          context.fillStyle = label.colour;
          context.fillText(label.text, x, y + offset);
        });
      }
      context.restore();
    });
  }

  /** The labels grouped by candle time, in the given order. */
  private stacks(): readonly (readonly CentreLabel[])[] {
    const byTime = new Map<Time, CentreLabel[]>();
    for (const label of this.labels) {
      byTime.set(label.time, [...(byTime.get(label.time) ?? []), label]);
    }
    return [...byTime.values()];
  }
}
