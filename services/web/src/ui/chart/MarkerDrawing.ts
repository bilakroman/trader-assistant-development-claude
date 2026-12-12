import { SeriesMarker, SeriesMarkerShape, Time, UTCTimestamp } from 'lightweight-charts';
import { Candle } from '../../domain/Candle';
import { MarkerShape, MarkerSide } from '../../domain/MarkerAppearance';
import { MarketSnapshot } from '../../domain/MarketSnapshot';
import { PlacedMarker } from '../../domain/PlacedMarker';
import { CentreLabel } from './CentreLabelsPrimitive';

const MILLISECONDS_PER_SECOND = 1000;
const TOOLTIP_SEPARATOR = '\n';

interface ShapeStyle {
  readonly shape: SeriesMarkerShape;
  /** The library's size factor; 0 draws the text alone. */
  readonly size: number;
}

// The charting library has no speech-bubble shape; a square stands for it. A label is its own marker.
const SHAPE_STYLES: Readonly<Record<MarkerShape, ShapeStyle>> = {
  arrowUp: { shape: 'arrowUp', size: 1 },
  arrowDown: { shape: 'arrowDown', size: 1 },
  circle: { shape: 'circle', size: 1 },
  bubble: { shape: 'square', size: 1 },
  label: { shape: 'circle', size: 0 },
};

/**
 * A snapshot's markers in the terms of the chart: those above and below a candle are the library's
 * series markers, those in the centre of the body are labels of their own (the library neither
 * centres text on a price nor stacks markers placed on one).
 */
export class MarkerDrawing {
  constructor(private readonly snapshot: MarketSnapshot) {}

  static timeOf(milliseconds: number): UTCTimestamp {
    return Math.floor(milliseconds / MILLISECONDS_PER_SECOND) as UTCTimestamp;
  }

  /** Markers on one candle share its time; the chart stacks them, each with its own label. */
  seriesMarkers(): SeriesMarker<Time>[] {
    return this.snapshot.markers.flatMap((marker) => this.seriesMarker(marker));
  }

  /** The labels drawn in the centre of a candle body, halfway between its open and close. */
  centreLabels(): CentreLabel[] {
    const candles = new Map(this.snapshot.candles.map((candle) => [candle.openTimeMs, candle]));
    return this.snapshot.markers.flatMap((marker) => {
      const candle = candles.get(marker.candleOpenTimeMs);
      return marker.appearance.side === 'center' && candle !== undefined
        ? [this.centreLabel(marker, candle)]
        : [];
    });
  }

  /** The tooltip lines of all markers of each candle time. */
  tooltips(): ReadonlyMap<number, string> {
    const byTime = new Map<number, string[]>();
    for (const marker of this.snapshot.markers) {
      const time = MarkerDrawing.timeOf(marker.candleOpenTimeMs);
      byTime.set(time, [...(byTime.get(time) ?? []), marker.tooltip]);
    }
    return new Map([...byTime].map(([time, texts]) => [time, texts.join(TOOLTIP_SEPARATOR)]));
  }

  private seriesMarker(marker: PlacedMarker): SeriesMarker<Time>[] {
    const { side, shape, colour } = marker.appearance;
    if (side === 'center') {
      return [];
    }
    return [
      {
        id: marker.id,
        time: MarkerDrawing.timeOf(marker.candleOpenTimeMs),
        position: this.barPosition(side),
        ...SHAPE_STYLES[shape],
        color: colour,
        text: marker.label,
      },
    ];
  }

  private barPosition(side: Exclude<MarkerSide, 'center'>): 'aboveBar' | 'belowBar' {
    return side === 'above' ? 'aboveBar' : 'belowBar';
  }

  private centreLabel(marker: PlacedMarker, candle: Candle): CentreLabel {
    return {
      time: MarkerDrawing.timeOf(marker.candleOpenTimeMs),
      price: (Number(candle.open) + Number(candle.close)) / 2,
      text: marker.label,
      colour: marker.appearance.colour,
    };
  }
}
