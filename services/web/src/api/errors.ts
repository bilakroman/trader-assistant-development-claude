/** The gateway answered with something the contract does not allow. */
export class InvalidPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'InvalidPayloadError';
  }
}

/** A REST request did not succeed. */
export class RestRequestError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'RestRequestError';
  }
}
