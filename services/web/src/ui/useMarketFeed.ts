import { useEffect, useState } from 'react';
import { MarketFeed } from '../api/MarketFeed';
import { MarketSnapshot } from '../domain/MarketSnapshot';

export interface MarketState {
  readonly connected: boolean;
  readonly snapshot: MarketSnapshot;
}

/** Runs the feed for the lifetime of the component and exposes what it reports. */
export function useMarketFeed(feed: MarketFeed): MarketState {
  const [connected, setConnected] = useState(false);
  const [snapshot, setSnapshot] = useState(MarketSnapshot.empty());

  useEffect(() => {
    feed.start({ onConnectionChange: setConnected, onSnapshot: setSnapshot });
    return () => {
      feed.stop();
    };
  }, [feed]);

  return { connected, snapshot };
}
