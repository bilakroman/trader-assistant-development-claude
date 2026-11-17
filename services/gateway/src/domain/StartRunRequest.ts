import { ValidationError } from './errors';
import { Instrument } from './Instrument';
import { jsonObjects } from './JsonObject';

/** Body of POST /api/v1/runs: the instrument only (StartRunRequest of gateway.openapi.yaml). */
export class StartRunRequest {
  private constructor(private readonly instrument: Instrument) {}

  /** Throws ValidationError when the body is not a valid start request. */
  static parse(value: unknown): StartRunRequest {
    const object = jsonObjects.asObject(value);
    if (object === undefined) {
      throw new ValidationError('body must be a JSON object');
    }
    const unknownMember = Object.keys(object).find((member) => member !== 'instrument');
    if (unknownMember !== undefined) {
      throw new ValidationError(`body has an unknown member: ${unknownMember}`);
    }
    return new StartRunRequest(Instrument.of(object['instrument']));
  }

  toJSON(): { instrument: string } {
    return { instrument: this.instrument.code };
  }
}
