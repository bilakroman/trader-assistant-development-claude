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
  Time,
  TickMarkType,
  UTCTimestamp,
} from 'lightweight-charts';
import { Candle } from '../../domain/Candle';
import { MarketSnapshot } from '../../domain/MarketSnapshot';
import { PlacedMarker } from '../../domain/PlacedMarker';
import { ChartAdapter } from './ChartAdapter';
import { LocalTimeZone } from './LocalTimeZone';

const MILLISECONDS_PER_SECOND = 1000;
const MARKER_COLOR = '#f59e0b';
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
  }

  draw(snapshot: MarketSnapshot): void {
    this.series.setData(snapshot.candles.map((candle) => this.toBar(candle)));
    this.markers.setMarkers(snapshot.markers.map((marker) => this.toMarker(marker)));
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
      position: 'aboveBar',
      shape: 'arrowDown',
      color: MARKER_COLOR,
      text: marker.label,
    };
  }

  private toTime(milliseconds: number): UTCTimestamp {
    return Math.floor(milliseconds / MILLISECONDS_PER_SECOND) as UTCTimestamp;
  }
}
