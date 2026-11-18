import { useEffect, useState } from 'react';
import { MarketFeed } from '../api/MarketFeed';
import { PageView } from '../domain/PageView';

const REFRESH_INTERVAL_MS = 1000;

/** Runs the feed for the lifetime of the component and returns what the page shows. */
export function useFeedView(feed: MarketFeed, onSessionEnded: () => void): PageView {
  const [view, setView] = useState(() => feed.view());

  useEffect(() => {
    feed.start({ onView: setView, onSessionEnded });
    // The age of the data changes with time alone, so the view is refreshed every second.
    const timer = setInterval(() => {
      feed.refresh();
    }, REFRESH_INTERVAL_MS);
    return () => {
      clearInterval(timer);
      feed.stop();
    };
  }, [feed, onSessionEnded]);

  return view;
}
