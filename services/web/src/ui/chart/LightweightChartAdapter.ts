import {
  CandlestickData,
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  IChartApi,
  ISeriesApi,
  ISeriesMarkersPluginApi,
  SeriesMarker,
  SeriesMarkerBarPosition,
  SeriesMarkerShape,
  Time,
  TickMarkType,
  UTCTimestamp,
} from 'lightweight-charts';
import { Candle } from '../../domain/Candle';
import { MarkerColour, MarkerShape, MarkerSide } from '../../domain/MarkerAppearance';
import { MarketSnapshot } from '../../domain/MarketSnapshot';
import { PlacedMarker } from '../../domain/PlacedMarker';
import { ChartAdapter } from './ChartAdapter';
import { LocalTimeZone } from './LocalTimeZone';

const MILLISECONDS_PER_SECOND = 1000;
const MARKER_COLORS: Readonly<Record<MarkerColour, string>> = {
  green: '#22c55e',
  red: '#ef4444',
  neutral: '#94a3b8',
};
// The charting library has no speech-bubble shape; a square stands for it.
const MARKER_SHAPES: Readonly<Record<MarkerShape, SeriesMarkerShape>> = {
  arrowUp: 'arrowUp',
  arrowDown: 'arrowDown',
  circle: 'circle',
  bubble: 'square',
};
const MARKER_POSITIONS: Readonly<Record<MarkerSide, SeriesMarkerBarPosition>> = {
  above: 'aboveBar',
  below: 'belowBar',
};
const TOOLTIP_SEPARATOR = '\n';
const UP_COLOR = '#26a69a';
const DOWN_COLOR = '#ef5350';
const BACKGROUND_COLOR = '#0f172a';
const TEXT_COLOR = '#cbd5e1';
const GRID_COLOR = '#1e293b';

/** TradingView Lightweight Charts behind the ChartAdapter port. Times are shown in the local time zone. */
export class LightweightChartAdapter implements ChartAdapter {
  private readonly chart: IChartApi;
  private readonly series: ISeriesApi<'Candlestick'>;
  private readonly markers: ISeriesMarkersPluginApi<Time>;
  private tooltips = new Map<number, string>();

  constructor(container: HTMLElement, zone: LocalTimeZone) {
    this.chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: BACKGROUND_COLOR },
        textColor: TEXT_COLOR,
      },
      grid: { vertLines: { color: GRID_COLOR }, horzLines: { color: GRID_COLOR } },
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: (time: Time, type: TickMarkType): string =>
          zone.formatTick(Number(time) * MILLISECONDS_PER_SECOND, type),
      },
      localization: {
        timeFormatter: (time: Time): string =>
          zone.formatInstant(Number(time) * MILLISECONDS_PER_SECOND),
      },
    });
    this.series = this.chart.addSeries(CandlestickSeries, {
      upColor: UP_COLOR,
      downColor: DOWN_COLOR,
      wickUpColor: UP_COLOR,
      wickDownColor: DOWN_COLOR,
      borderVisible: false,
    });
    this.markers = createSeriesMarkers(this.series, []);
    // The library draws no tooltips; the text of the markers on the hovered candle is the container's title.
    this.chart.subscribeCrosshairMove((point) => {
      container.title =
        point.time === undefined ? '' : (this.tooltips.get(Number(point.time)) ?? '');
    });
  }

  draw(snapshot: MarketSnapshot): void {
    this.series.setData(snapshot.candles.map((candle) => this.toBar(candle)));
    this.markers.setMarkers(snapshot.markers.map((marker) => this.toMarker(marker)));
    this.tooltips = this.tooltipsOf(snapshot);
  }

  dispose(): void {
    this.chart.remove();
  }

  private toBar(candle: Candle): CandlestickData {
    return {
      time: this.toTime(candle.openTimeMs),
      open: Number(candle.open),
      high: Number(candle.high),
      low: Number(candle.low),
      close: Number(candle.close),
    };
  }

  /** Markers on one candle share its time; the chart stacks them, each with its own label. */
  private toMarker(marker: PlacedMarker): SeriesMarker<Time> {
    return {
      id: marker.id,
      time: this.toTime(marker.candleOpenTimeMs),
      position: MARKER_POSITIONS[marker.appearance.side],
      shape: MARKER_SHAPES[marker.appearance.shape],
      color: MARKER_COLORS[marker.appearance.colour],
      text: marker.label,
    };
  }

  private tooltipsOf(snapshot: MarketSnapshot): Map<number, string> {
    const byTime = new Map<number, string[]>();
    for (const marker of snapshot.markers) {
      const time = this.toTime(marker.candleOpenTimeMs);
      byTime.set(time, [...(byTime.get(time) ?? []), marker.tooltip]);
    }
    return new Map([...byTime].map(([time, texts]) => [time, texts.join(TOOLTIP_SEPARATOR)]));
  }

  private toTime(milliseconds: number): UTCTimestamp {
    return Math.floor(milliseconds / MILLISECONDS_PER_SECOND) as UTCTimestamp;
  }
}
