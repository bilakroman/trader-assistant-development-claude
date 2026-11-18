import { GetSession } from '../application/GetSession';
import { AccessDecision, AccessPolicy, AccessRequest, AccountStore } from '../application/ports';
import { sessionCookie } from './SessionCookie';

/**
 * Access needs a valid session (401 without one) of a user the account store still knows (403 otherwise,
 * for example after the account file was replaced while sessions were alive).
 */
export class SessionAccessPolicy implements AccessPolicy {
  constructor(
    private readonly getSession: GetSession,
    private readonly accounts: AccountStore,
  ) {}

  async decide(request: AccessRequest): Promise<AccessDecision> {
    const session = await this.getSession.execute(sessionCookie.valueIn(request.headers['cookie']));
    if (session === undefined) {
      return AccessDecision.unauthenticated();
    }
    if (this.accounts.find(session.username) === undefined) {
      return AccessDecision.forbidden();
    }
    return AccessDecision.granted(session);
  }
}
