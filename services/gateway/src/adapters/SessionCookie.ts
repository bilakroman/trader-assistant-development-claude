export const SESSION_COOKIE_NAME = 'ta_session';
const ATTRIBUTES = 'Path=/; HttpOnly; SameSite=Strict';
const EXPIRED = 'Expires=Thu, 01 Jan 1970 00:00:00 GMT';

/**
 * The session cookie: HttpOnly, SameSite=Strict, Path=/, no Max-Age. Not Secure in iteration 2 (plain HTTP on
 * 127.0.0.1); HTTPS and Secure come in MVP.
 */
export class SessionCookies {
  /** The value of the session cookie in a Cookie request header; undefined when it is not there. */
  valueIn(header: string | string[] | undefined): string | undefined {
    const text = Array.isArray(header) ? header.join('; ') : header;
    for (const pair of text?.split(';') ?? []) {
      const separator = pair.indexOf('=');
      if (separator > 0 && pair.slice(0, separator).trim() === SESSION_COOKIE_NAME) {
        return pair.slice(separator + 1).trim();
      }
    }
    return undefined;
  }

  /** Set-Cookie header value that starts the session. */
  issue(value: string): string {
    return `${SESSION_COOKIE_NAME}=${value}; ${ATTRIBUTES}`;
  }

  /** Set-Cookie header value that removes the cookie from the browser. */
  clear(): string {
    return `${SESSION_COOKIE_NAME}=; ${ATTRIBUTES}; ${EXPIRED}`;
  }
}

export const sessionCookie = new SessionCookies();
