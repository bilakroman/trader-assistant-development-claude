import { AllowAll } from '../../../src/adapters/AllowAll';

describe('AllowAll', () => {
  it('allows http requests and websocket handshakes', () => {
    const policy = new AllowAll();

    expect(policy.allows()).toBe(true);
  });
});
