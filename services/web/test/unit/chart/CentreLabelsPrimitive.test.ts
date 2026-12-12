import { SeriesAttachedParameter, Time } from 'lightweight-charts';
import { describe, expect, it } from 'vitest';
import { CentreLabelsPrimitive } from '../../../src/ui/chart/CentreLabelsPrimitive';

const FONT_SIZE = 10;

class RecordingContext {
  readonly texts: [string, number, number, string][] = [];
  font = '';
  textAlign = '';
  textBaseline = '';
  fillStyle = '';

  save(): void {}

  restore(): void {}

  fillText(text: string, x: number, y: number): void {
    this.texts.push([text, x, y, this.fillStyle]);
  }
}

const drawnBy = (primitive: CentreLabelsPrimitive): RecordingContext['texts'] => {
  const context = new RecordingContext();
  const target = {
    useMediaCoordinateSpace: (draw: (scope: { context: RecordingContext }) => void): void => {
      draw({ context });
    },
  };
  primitive
    .paneViews()[0]
    ?.renderer()
    ?.draw(target as never);
  return context.texts;
};

/** A chart that maps the time 1 to x = 50 and every price to itself; time 2 is out of the view. */
const attachment = {
  chart: {
    options: () => ({ layout: { fontSize: FONT_SIZE, fontFamily: 'sans' } }),
    timeScale: () => ({ timeToCoordinate: (time: number) => (time === 1 ? 50 : null) }),
  },
  series: { priceToCoordinate: (price: number) => price },
  requestUpdate: (): void => {},
} as unknown as SeriesAttachedParameter;

const label = (time: number, price: number, text: string) => ({
  time: time as Time,
  price,
  text,
  colour: `#00000${text}`,
});

describe('CentreLabelsPrimitive', () => {
  it('centres one label on its price', () => {
    const primitive = new CentreLabelsPrimitive();
    primitive.attached(attachment);
    primitive.setLabels([label(1, 100, '1')]);

    expect(drawnBy(primitive)).toEqual([['1', 50, 100, '#000001']]);
  });

  it('stacks the labels of one candle around the price and skips candles out of view', () => {
    const primitive = new CentreLabelsPrimitive();
    primitive.attached(attachment);
    primitive.setLabels([label(1, 100, '1'), label(1, 100, '2'), label(2, 100, '3')]);

    expect(drawnBy(primitive).map(([text, , y]) => [text, y])).toEqual([
      ['1', 94],
      ['2', 106],
    ]);
  });

  it('draws nothing once detached', () => {
    const primitive = new CentreLabelsPrimitive();
    primitive.attached(attachment);
    primitive.setLabels([label(1, 100, '1')]);
    primitive.detached();

    expect(drawnBy(primitive)).toEqual([]);
  });
});
