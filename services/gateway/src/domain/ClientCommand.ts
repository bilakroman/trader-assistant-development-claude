import { ValidationError } from './errors';
import { jsonObjects } from './JsonObject';
import { Subscription } from './Subscription';

const ACTIONS = ['subscribe', 'unsubscribe'] as const;
export type ClientAction = (typeof ACTIONS)[number];
const COMMAND_MEMBERS = ['action', 'subscription'];

/** A valid frame sent by a client (client_message of ws-message.schema.json). */
export class ClientCommand {
  private constructor(
    readonly action: ClientAction,
    readonly subscription: Subscription,
  ) {}

  /** Throws ValidationError when the text is not a valid client frame. */
  static parse(text: string): ClientCommand {
    const object = jsonObjects.parse(text);
    if (object === undefined) {
      throw new ValidationError('frame must be a JSON object');
    }
    const unknownMember = Object.keys(object).find((member) => !COMMAND_MEMBERS.includes(member));
    if (unknownMember !== undefined) {
      throw new ValidationError(`frame has an unknown member: ${unknownMember}`);
    }
    const action = ACTIONS.find((candidate) => candidate === object['action']);
    if (action === undefined) {
      throw new ValidationError(`action must be one of ${ACTIONS.join(', ')}`);
    }
    return new ClientCommand(action, Subscription.parse(object['subscription']));
  }
}
