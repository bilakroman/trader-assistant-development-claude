/** An internal service failed, timed out or answered with something the client must not see. */
export class UpstreamUnavailableError extends Error {
  constructor(
    readonly service: string,
    reason: string,
  ) {
    super(`${service}: ${reason}`);
    this.name = 'UpstreamUnavailableError';
  }
}

/** The request carries no valid session. */
export class UnauthenticatedError extends Error {
  constructor() {
    super('no valid session');
    this.name = 'UnauthenticatedError';
  }
}

/** The AccessPolicy refused the request. */
export class AccessDeniedError extends Error {
  constructor() {
    super('access denied');
    this.name = 'AccessDeniedError';
  }
}

/** Login failed; says nothing about which part of the credentials was wrong. */
export class InvalidCredentialsError extends Error {
  constructor() {
    super('invalid credentials');
    this.name = 'InvalidCredentialsError';
  }
}
