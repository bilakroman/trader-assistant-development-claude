import { readdirSync, readFileSync } from 'node:fs';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';

const SCHEMA_DIRECTORY = '/contracts/schemas';
const WS_BASE = 'https://trader-assistant.local/contracts/v1/ws-message.schema.json';

type Check = (data: unknown) => boolean;

/** Validators built from the authoritative schemas mounted at /contracts (never from copies). */
export class ContractSchemas {
  private readonly ajv = new Ajv2020({ strict: false, allErrors: true });

  constructor() {
    addFormats(this.ajv);
    for (const name of readdirSync(SCHEMA_DIRECTORY)) {
      this.ajv.addSchema(JSON.parse(readFileSync(`${SCHEMA_DIRECTORY}/${name}`, 'utf8')) as object);
    }
  }

  clientMessage(): Check {
    return this.byRef(`${WS_BASE}#/$defs/client_message`);
  }

  serverMessage(): Check {
    return this.byRef(`${WS_BASE}#/$defs/server_message`);
  }

  candle(): Check {
    return this.byRef('https://trader-assistant.local/contracts/v1/candle.schema.json');
  }

  run(): Check {
    return this.byRef('https://trader-assistant.local/contracts/v1/run.schema.json');
  }

  strategyEvent(): Check {
    return this.byRef('https://trader-assistant.local/contracts/v1/strategy-event.schema.json');
  }

  source(): Check {
    return this.byRef('https://trader-assistant.local/contracts/v1/market-source.schema.json');
  }

  problem(): Check {
    return this.byRef('https://trader-assistant.local/contracts/v1/error.schema.json');
  }

  private byRef(ref: string): Check {
    const validate = this.ajv.getSchema(ref);
    if (validate === undefined) {
      throw new Error(`schema not found: ${ref}`);
    }
    return (data: unknown): boolean => validate(data) === true;
  }
}
