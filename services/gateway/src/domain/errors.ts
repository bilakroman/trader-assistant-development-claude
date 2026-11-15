/** Input of a client (REST query or WebSocket frame) that breaks the contract. */
export class ValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'ValidationError';
  }
}

/** A Kafka message that does not match its schema; the consumer logs it and skips it. */
export class MalformedMessageError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'MalformedMessageError';
  }
}
