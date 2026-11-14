import { AccessPolicy } from '../application/ports';

/** Iteration 1 access policy: every request and every handshake is allowed. */
export class AllowAll implements AccessPolicy {
  allows(): boolean {
    return true;
  }
}
