import { useEffect, useRef } from 'react';
import { MarketSnapshot } from '../domain/MarketSnapshot';
import { ChartAdapter, ChartFactory } from './chart/ChartAdapter';

interface ChartPanelProps {
  readonly snapshot: MarketSnapshot;
  readonly chartFactory: ChartFactory;
}

/** The chart container; its data-* attributes describe exactly what was handed to the chart. */
export function ChartPanel({ snapshot, chartFactory }: ChartPanelProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const adapterRef = useRef<ChartAdapter | null>(null);

  useEffect(() => {
    if (containerRef.current === null) {
      return undefined;
    }
    adapterRef.current = chartFactory(containerRef.current);
    return () => {
      adapterRef.current?.dispose();
      adapterRef.current = null;
    };
  }, [chartFactory]);

  useEffect(() => {
    adapterRef.current?.draw(snapshot);
  }, [snapshot, chartFactory]);

  return (
    <div
      ref={containerRef}
      className="chart"
      data-testid="chart"
      data-candle-count={snapshot.candleCount}
      data-last-open-time={snapshot.lastOpenTime()}
      data-last-close={snapshot.lastClose()}
      data-marker-count={snapshot.markerCount}
    />
  );
}
