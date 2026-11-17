/** The gateway answered with something the contract does not allow. */
export class InvalidPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'InvalidPayloadError';
  }
}

/** The session is missing or ended: REST answered 401 or the socket closed with 4401. */
export class UnauthorizedError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'UnauthorizedError';
  }
}

/** The gateway answered with an RFC 9457 problem (contracts/schemas/error.schema.json). */
export class ApiProblemError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly retryable: boolean,
  ) {
    super(message);
    this.name = 'ApiProblemError';
  }

  hasCode(code: string): boolean {
    return this.code === code;
  }
}

/** No answer at all: the request could not reach the gateway. */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'NetworkError';
  }
}
