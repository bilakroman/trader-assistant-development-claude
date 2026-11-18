import { ValidationError } from './errors';
import { jsonObjects } from './JsonObject';

const MAX_USERNAME_LENGTH = 64;
const MAX_PASSWORD_LENGTH = 256;
const MEMBERS = ['username', 'password'];

/** Body of POST /api/v1/session (LoginRequest of gateway.openapi.yaml). */
export class Credentials {
  private constructor(
    readonly username: string,
    readonly password: string,
  ) {}

  /** Throws ValidationError when the body is not a valid login request. */
  static parse(value: unknown): Credentials {
    const object = jsonObjects.asObject(value);
    if (object === undefined) {
      throw new ValidationError('body must be a JSON object');
    }
    const unknownMember = Object.keys(object).find((member) => !MEMBERS.includes(member));
    if (unknownMember !== undefined) {
      throw new ValidationError(`body has an unknown member: ${unknownMember}`);
    }
    return new Credentials(
      Credentials.text(object['username'], 'username', MAX_USERNAME_LENGTH),
      Credentials.text(object['password'], 'password', MAX_PASSWORD_LENGTH),
    );
  }

  private static text(value: unknown, name: string, maxLength: number): string {
    if (typeof value !== 'string' || value.length < 1 || value.length > maxLength) {
      throw new ValidationError(`${name} must be a string of 1 to ${String(maxLength)} characters`);
    }
    return value;
  }
}
