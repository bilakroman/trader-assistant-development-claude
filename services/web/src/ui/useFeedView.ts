import { useEffect, useState } from 'react';
import { MarketFeed } from '../api/MarketFeed';
import { PageView } from '../domain/PageView';

/** Runs the feed for the lifetime of the component and returns what the page shows. */
export function useFeedView(feed: MarketFeed, onSessionEnded: () => void): PageView {
  const [view, setView] = useState(() => feed.view());

  useEffect(() => {
    feed.start({ onView: setView, onSessionEnded });
    // The age of the data changes with time alone, so the view is refreshed on a timer.
    const timer = setInterval(() => {
      feed.refresh();
    }, feed.refreshIntervalMs());
    return () => {
      clearInterval(timer);
      feed.stop();
    };
  }, [feed, onSessionEnded]);

  return view;
}
