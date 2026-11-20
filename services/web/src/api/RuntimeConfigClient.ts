import { InvalidModelError } from '../domain/errors';
import { RuntimeConfig, RuntimeConfigRecord } from '../domain/RuntimeConfig';
import { Fetcher } from './Fetcher';
import { PayloadReader } from './payload';

const CONFIG_PATH = '/config.json';
const HTTP_OK = 200;

/** Reads the runtime configuration that the container wrote at start; the page needs it before anything else. */
export class RuntimeConfigClient {
  constructor(
    private readonly fetcher: Fetcher,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** Rejects with an error whose message says what is wrong when there is no usable configuration. */
  async load(): Promise<RuntimeConfig> {
    let body: unknown;
    try {
      const response = await this.fetcher.request('GET', CONFIG_PATH);
      if (response.status !== HTTP_OK) {
        throw new InvalidModelError(`${CONFIG_PATH} answered ${String(response.status)}`);
      }
      body = await response.json();
    } catch (error) {
      if (error instanceof InvalidModelError) {
        throw error;
      }
      throw new InvalidModelError(`${CONFIG_PATH} could not be read`);
    }
    return RuntimeConfig.parse(this.reader.record(body, CONFIG_PATH) as RuntimeConfigRecord);
  }
}
