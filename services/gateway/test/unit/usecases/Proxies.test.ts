import { OutcomesProxy } from '../../../src/application/OutcomesProxy';
import { UpstreamUnavailableError } from '../../../src/application/errors';
import { RunsProxy } from '../../../src/application/RunsProxy';
import { ValidationError } from '../../../src/domain/errors';
import { RecordingLogger } from '../support/fixtures';
import { StubUpstream } from '../support/fakes';

const CID = '8a3c1c0e-2f55-4a5e-9d3e-5f6f5f0f9a01';
const RUN_ID = '0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77';
const ACCEPTED = { status: 202, contentType: 'application/json', body: '{"run_id":"x"}' };

describe('RunsProxy', () => {
  it('forwards a start request with only the instrument and returns the upstream answer', async () => {
    const upstream = new StubUpstream(ACCEPTED);

    const result = await new RunsProxy(upstream, new RecordingLogger()).startRun(
      { instrument: 'EURUSD' },
      CID,
    );

    expect(result).toEqual(ACCEPTED);
    expect(upstream.requests).toEqual([
      {
        method: 'POST',
        path: '/api/v1/runs',
        query: '',
        body: '{"instrument":"EURUSD"}',
        correlationId: CID,
      },
    ]);
  });

  it.each([
    undefined,
    'EURUSD',
    {},
    { instrument: 'eurusd' },
    { instrument: 'EURUSD', mode: 'live' },
  ])('rejects the start body %j without calling the upstream', async (body) => {
    const upstream = new StubUpstream(ACCEPTED);

    await expect(
      new RunsProxy(upstream, new RecordingLogger()).startRun(body, CID),
    ).rejects.toBeInstanceOf(ValidationError);
    expect(upstream.requests).toHaveLength(0);
  });

  it('forwards latest, get and stop with the correlation id', async () => {
    const upstream = new StubUpstream({ status: 200, contentType: 'application/json', body: '{}' });
    const proxy = new RunsProxy(upstream, new RecordingLogger());

    await proxy.latestRun(CID);
    await proxy.getRun(RUN_ID, CID);
    await proxy.stopRun(RUN_ID, CID);

    expect(upstream.requests.map((request) => `${request.method} ${request.path}`)).toEqual([
      'GET /api/v1/runs/latest',
      `GET /api/v1/runs/${RUN_ID}`,
      `POST /api/v1/runs/${RUN_ID}/stop`,
    ]);
    expect(upstream.requests.every((request) => request.correlationId === CID)).toBe(true);
  });

  it.each(['latestish', '123', ''])('rejects the run id %j', async (runId) => {
    const upstream = new StubUpstream(ACCEPTED);
    const proxy = new RunsProxy(upstream, new RecordingLogger());

    await expect(proxy.getRun(runId, CID)).rejects.toBeInstanceOf(ValidationError);
    await expect(proxy.stopRun(runId, CID)).rejects.toBeInstanceOf(ValidationError);
    expect(upstream.requests).toHaveLength(0);
  });

  it('passes a problem body through and logs an unavailable upstream with the correlation id', async () => {
    const problem = {
      status: 409,
      contentType: 'application/problem+json',
      body: '{"code":"CONFLICT"}',
    };
    const logger = new RecordingLogger();

    expect(await new RunsProxy(new StubUpstream(problem), logger).latestRun(CID)).toEqual(problem);
    await expect(
      new RunsProxy(
        new StubUpstream(new UpstreamUnavailableError('strategy-management', 'timeout')),
        logger,
      ).latestRun(CID),
    ).rejects.toBeInstanceOf(UpstreamUnavailableError);
    expect(logger.lines.at(-1)).toMatchObject({
      level: 'error',
      fields: { correlation_id: CID },
    });
  });
});

describe('OutcomesProxy', () => {
  const page = {
    status: 200,
    contentType: 'application/json',
    body: '{"items":[],"next_after_sequence":null}',
  };

  it('forwards the validated query and returns the page unchanged', async () => {
    const upstream = new StubUpstream(page);

    const result = await new OutcomesProxy(upstream, new RecordingLogger()).listRunEvents(
      RUN_ID,
      { after_sequence: '10', limit: '50', other: 'dropped' },
      CID,
    );

    expect(result).toEqual(page);
    expect(upstream.requests).toEqual([
      {
        method: 'GET',
        path: `/api/v1/runs/${RUN_ID}/events`,
        query: 'after_sequence=10&limit=50',
        correlationId: CID,
      },
    ]);
  });

  it('forwards no query when the client sent none', async () => {
    const upstream = new StubUpstream(page);

    await new OutcomesProxy(upstream, new RecordingLogger()).listRunEvents(RUN_ID, {}, CID);

    expect(upstream.requests[0]?.query).toBe('');
  });

  it.each([
    ['not-a-uuid', {}],
    [RUN_ID, { limit: '0' }],
    [RUN_ID, { limit: '1001' }],
    [RUN_ID, { limit: 'many' }],
    [RUN_ID, { after_sequence: '-1' }],
  ])('rejects %s with %j', async (runId, query) => {
    const upstream = new StubUpstream(page);
    const proxy = new OutcomesProxy(upstream, new RecordingLogger());

    await expect(proxy.listRunEvents(runId, query, CID)).rejects.toBeInstanceOf(ValidationError);
    expect(upstream.requests).toHaveLength(0);
  });
});
