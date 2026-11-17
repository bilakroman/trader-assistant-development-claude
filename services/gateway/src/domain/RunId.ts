import { ValidationError } from './errors';

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Identifier of a run: a UUID, the {run_id} path parameter of gateway.openapi.yaml. */
export class RunId {
  private constructor(readonly text: string) {}

  /** Throws ValidationError when the value is not a UUID. */
  static of(value: unknown): RunId {
    if (typeof value !== 'string' || !UUID_PATTERN.test(value)) {
      throw new ValidationError('run_id must be a UUID');
    }
    return new RunId(value);
  }
}
