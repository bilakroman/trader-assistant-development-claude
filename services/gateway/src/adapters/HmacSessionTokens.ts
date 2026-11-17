import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { SessionTokens } from '../application/ports';

const SESSION_ID_BYTES = 32;
const SEPARATOR = '.';

/** Session ids of 32 random bytes; the cookie value is the id followed by its HMAC-SHA256 under the signing key. */
export class HmacSessionTokens implements SessionTokens {
  constructor(private readonly signingKey: string) {}

  issue(): { readonly sessionId: string; readonly cookieValue: string } {
    const sessionId = randomBytes(SESSION_ID_BYTES).toString('base64url');
    return { sessionId, cookieValue: `${sessionId}${SEPARATOR}${this.signatureOf(sessionId)}` };
  }

  verify(cookieValue: string): string | undefined {
    const separator = cookieValue.indexOf(SEPARATOR);
    if (separator < 1) {
      return undefined;
    }
    const sessionId = cookieValue.slice(0, separator);
    const supplied = Buffer.from(cookieValue.slice(separator + 1));
    const expected = Buffer.from(this.signatureOf(sessionId));
    if (supplied.length !== expected.length || !timingSafeEqual(supplied, expected)) {
      return undefined;
    }
    return sessionId;
  }

  private signatureOf(sessionId: string): string {
    return createHmac('sha256', this.signingKey).update(sessionId).digest('base64url');
  }
}
