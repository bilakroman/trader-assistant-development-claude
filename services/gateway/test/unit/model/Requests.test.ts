import { Credentials } from '../../../src/domain/Credentials';
import { ValidationError } from '../../../src/domain/errors';
import { EventsQuery } from '../../../src/domain/EventsQuery';
import { RunId } from '../../../src/domain/RunId';
import { StartRunRequest } from '../../../src/domain/StartRunRequest';

describe('Credentials', () => {
  it('parses a login request', () => {
    expect(Credentials.parse({ username: 'owner', password: 'secret' })).toMatchObject({
      username: 'owner',
      password: 'secret',
    });
  });

  it.each([
    undefined,
    'owner',
    [],
    {},
    { username: 'owner' },
    { password: 'secret' },
    { username: '', password: 'secret' },
    { username: 'owner', password: '' },
    { username: 'o'.repeat(65), password: 'secret' },
    { username: 'owner', password: 'p'.repeat(257) },
    { username: 1, password: 'secret' },
    { username: 'owner', password: 'secret', remember: true },
  ])('rejects %j', (body) => {
    expect(() => Credentials.parse(body)).toThrow(ValidationError);
  });

  it('accepts the longest allowed values', () => {
    expect(() =>
      Credentials.parse({ username: 'o'.repeat(64), password: 'p'.repeat(256) }),
    ).not.toThrow();
  });
});

describe('RunId', () => {
  it('accepts a UUID', () => {
    expect(RunId.of('0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77').text).toBe(
      '0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77',
    );
  });

  it.each([
    undefined,
    1,
    'latest',
    '0b7e3a8c-1d6e-4c0e-8f53',
    '../0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77',
  ])('rejects %j', (value) => {
    expect(() => RunId.of(value)).toThrow(ValidationError);
  });
});

describe('StartRunRequest', () => {
  it('serialises the instrument only', () => {
    expect(JSON.stringify(StartRunRequest.parse({ instrument: 'EURUSD' }))).toBe(
      '{"instrument":"EURUSD"}',
    );
  });

  it.each([
    undefined,
    null,
    [],
    {},
    { instrument: 'eurusd' },
    { instrument: 'EURUSD', timeframe: 'M1' },
  ])('rejects %j', (body) => {
    expect(() => StartRunRequest.parse(body)).toThrow(ValidationError);
  });
});

describe('EventsQuery', () => {
  it('forwards only the parameters that were sent, in a fixed order', () => {
    expect(EventsQuery.parse({ limit: '5', after_sequence: '0' }).toQueryString()).toBe(
      'after_sequence=0&limit=5',
    );
    expect(EventsQuery.parse({}).toQueryString()).toBe('');
  });

  it.each([
    { limit: '0' },
    { limit: '1001' },
    { limit: '1.5' },
    { after_sequence: '-1' },
    { limit: ['1', '2'] },
  ])('rejects %j', (query) => {
    expect(() => EventsQuery.parse(query)).toThrow(ValidationError);
  });

  it('accepts the limits 1 and 1000', () => {
    expect(EventsQuery.parse({ limit: '1' }).toQueryString()).toBe('limit=1');
    expect(EventsQuery.parse({ limit: '1000' }).toQueryString()).toBe('limit=1000');
  });
});
