/** Raised when a model object is built from data that breaks the contract. */
export class InvalidModelError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'InvalidModelError';
  }
}
