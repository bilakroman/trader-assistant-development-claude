import { Subscription } from './Subscription';

/** In-memory record of which connection listens to which subscription. */
export class SubscriptionRegistry {
  private readonly subscribersByKey = new Map<string, Set<string>>();

  /** Idempotent: subscribing twice keeps one subscription. */
  add(connectionId: string, subscription: Subscription): void {
    const key = subscription.key();
    const subscribers = this.subscribersByKey.get(key) ?? new Set<string>();
    subscribers.add(connectionId);
    this.subscribersByKey.set(key, subscribers);
  }

  /** Returns false when the connection had no such subscription. */
  remove(connectionId: string, subscription: Subscription): boolean {
    const key = subscription.key();
    const subscribers = this.subscribersByKey.get(key);
    if (subscribers?.delete(connectionId) !== true) {
      return false;
    }
    if (subscribers.size === 0) {
      this.subscribersByKey.delete(key);
    }
    return true;
  }

  removeConnection(connectionId: string): void {
    for (const key of [...this.subscribersByKey.keys()]) {
      const subscribers = this.subscribersByKey.get(key);
      subscribers?.delete(connectionId);
      if (subscribers?.size === 0) {
        this.subscribersByKey.delete(key);
      }
    }
  }

  subscribersOf(subscription: Subscription): readonly string[] {
    return [...(this.subscribersByKey.get(subscription.key()) ?? [])];
  }
}
