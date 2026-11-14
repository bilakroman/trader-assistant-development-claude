/** A parsed JSON object whose members have not been validated yet. */
export type JsonObject = { readonly [member: string]: unknown };

export class JsonObjects {
  /** Parses text into a JSON object; anything else (array, scalar, invalid JSON) yields undefined. */
  parse(text: string): JsonObject | undefined {
    try {
      return this.asObject(JSON.parse(text));
    } catch {
      return undefined;
    }
  }

  asObject(value: unknown): JsonObject | undefined {
    if (typeof value !== 'object' || value === null || Array.isArray(value)) {
      return undefined;
    }
    return value as JsonObject;
  }
}

export const jsonObjects = new JsonObjects();
