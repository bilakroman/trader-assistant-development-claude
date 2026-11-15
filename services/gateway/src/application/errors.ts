/** market-data failed, timed out or answered with something other than 200. */
export class UpstreamUnavailableError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'UpstreamUnavailableError';
  }
}

/** The AccessPolicy refused the request. */
export class AccessDeniedError extends Error {
  constructor() {
    super('access denied');
    this.name = 'AccessDeniedError';
  }
}
