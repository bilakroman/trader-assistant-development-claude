import {
  CandlestickData,
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  IChartApi,
  ISeriesApi,
  ISeriesMarkersPluginApi,
  Time,
  TickMarkType,
} from 'lightweight-charts';
import { Candle } from '../../domain/Candle';
import { MarketSnapshot } from '../../domain/MarketSnapshot';
import { CentreLabelsPrimitive } from './CentreLabelsPrimitive';
import { ChartAdapter } from './ChartAdapter';
import { LocalTimeZone } from './LocalTimeZone';
import { MarkerDrawing } from './MarkerDrawing';

const MILLISECONDS_PER_SECOND = 1000;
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
  private readonly centreLabels = new CentreLabelsPrimitive();
  private tooltips: ReadonlyMap<number, string> = new Map();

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
    this.series.attachPrimitive(this.centreLabels);
    // The library draws no tooltips; the text of the markers on the hovered candle is the container's title.
    this.chart.subscribeCrosshairMove((point) => {
      container.title =
        point.time === undefined ? '' : (this.tooltips.get(Number(point.time)) ?? '');
    });
  }

  draw(snapshot: MarketSnapshot): void {
    this.series.setData(snapshot.candles.map((candle) => this.toBar(candle)));
    const drawing = new MarkerDrawing(snapshot);
    this.markers.setMarkers(drawing.seriesMarkers());
    this.centreLabels.setLabels(drawing.centreLabels());
    this.tooltips = drawing.tooltips();
  }

  dispose(): void {
    this.chart.remove();
  }

  private toBar(candle: Candle): CandlestickData {
    return {
      time: MarkerDrawing.timeOf(candle.openTimeMs),
      open: Number(candle.open),
      high: Number(candle.high),
      low: Number(candle.low),
      close: Number(candle.close),
    };
  }
}
