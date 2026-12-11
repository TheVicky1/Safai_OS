import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, SafaiApiClient } from '../apiClient';
import {
  canCitizenVerify,
  formatWasteClass,
  getStatusMeta,
} from '../contracts';
import {
  DEMO_CITIZEN_ID,
  DEMO_DRIVER_ID,
  INITIAL_DEMO_INCIDENTS,
} from '../demoData';
import { formatRelativeTime } from '../index';

describe('Shared SafaiOS contracts', () => {
  it('formats all five fixed YOLO11s waste classes', () => {
    expect(formatWasteClass('plastic_bottle')).toBe('Plastic Bottle');
    expect(formatWasteClass('plastic_wrapper_bag')).toBe('Plastic Wrapper / Bag');
    expect(formatWasteClass('paper_cardboard')).toBe('Paper / Cardboard');
    expect(formatWasteClass('glass_bottle_container')).toBe('Glass Bottle / Container');
    expect(formatWasteClass('metal_can')).toBe('Metal Can');
  });

  it('enforces self-verification denial for cleanup performers', () => {
    const incident = INITIAL_DEMO_INCIDENTS[0];
    expect(canCitizenVerify(incident, DEMO_CITIZEN_ID)).toBe(true);
    expect(canCitizenVerify(incident, DEMO_DRIVER_ID)).toBe(false);

    const selfCleaned = {
      ...incident,
      cleanup_evidence: {
        ...incident.cleanup_evidence!,
        performer_id: DEMO_CITIZEN_ID,
      },
    };
    expect(canCitizenVerify(selfCleaned, DEMO_CITIZEN_ID)).toBe(false);
  });

  it('returns status metadata for RESOLUTION_REQUIRED', () => {
    expect(getStatusMeta('RESOLUTION_REQUIRED')).toEqual({
      label: 'Resolution Required',
      tone: 'danger',
    });
  });
});

describe('SafaiApiClient timeout and structured ApiError handling', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('parses FastAPI JSON detail and x-request-id into ApiError', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Incident not found' }), {
        status: 404,
        statusText: 'Not Found',
        headers: { 'content-type': 'application/json', 'x-request-id': 'req-404-abc' },
      })
    );

    const client = new SafaiApiClient({ baseUrl: 'https://api.safaios.test', getToken: () => null });
    await expect(client.getIncident('missing-id')).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      detail: 'Incident not found',
      message: 'Incident not found',
      requestId: 'req-404-abc',
    });
  });

  it('formats FastAPI validation error arrays into a readable ApiError detail', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: [{ loc: ['body', 'latitude'], msg: 'Input should be a valid number' }],
          request_id: 'req-422-xyz',
        }),
        { status: 422, statusText: 'Unprocessable Entity' }
      )
    );

    const client = new SafaiApiClient({ baseUrl: 'https://api.safaios.test', getToken: () => 'tok' });
    await expect(client.getHealth()).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      detail: 'body.latitude: Input should be a valid number',
      requestId: 'req-422-xyz',
    });
  });

  it('falls back to statusText when error body is non-JSON', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('<html>Bad Gateway</html>', {
        status: 502,
        statusText: 'Bad Gateway',
        headers: { 'content-type': 'text/html' },
      })
    );

    const client = new SafaiApiClient({ baseUrl: 'https://api.safaios.test', getToken: () => null });
    await expect(client.getHealth()).rejects.toMatchObject({
      name: 'ApiError',
      status: 502,
      detail: 'Bad Gateway',
    });
  });

  it('aborts hung requests on timeout and clears timer in finally', async () => {
    vi.useFakeTimers();
    const clearTimeoutSpy = vi.spyOn(globalThis, 'clearTimeout');
    let observedSignal: AbortSignal | undefined;

    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      observedSignal = init?.signal ?? undefined;
      return new Promise((_resolve, reject) => {
        observedSignal?.addEventListener('abort', () => {
          reject(new DOMException('The operation was aborted.', 'AbortError'));
        });
      });
    });

    const client = new SafaiApiClient({
      baseUrl: 'https://api.safaios.test',
      getToken: () => null,
      timeoutMs: 250,
    });

    const pending = client.getHealth();
    const assertion = expect(pending).rejects.toThrow(ApiError);
    await vi.advanceTimersByTimeAsync(250);
    await assertion;

    expect(observedSignal?.aborted).toBe(true);
    expect(clearTimeoutSpy).toHaveBeenCalled();
  });

  it('preserves caller cancellation that happens before the timeout fires', async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('Caller aborted', 'AbortError'));
        });
      });
    });

    const client = new SafaiApiClient({
      baseUrl: 'https://api.safaios.test',
      getToken: () => null,
      timeoutMs: 500,
    });
    const caller = new AbortController();
    const pending = client.getHealth({ signal: caller.signal });
    const assertion = expect(pending).rejects.toMatchObject({ name: 'AbortError' });
    caller.abort();
    await vi.advanceTimersByTimeAsync(600);
    await assertion;
  });

  it('keeps timeout active while reading response JSON and supports per-request timeout overrides', async () => {
    vi.useFakeTimers();
    const clearTimeoutSpy = vi.spyOn(globalThis, 'clearTimeout');
    let observedSignal: AbortSignal | undefined;

    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      observedSignal = init?.signal ?? undefined;
      return Promise.resolve({
        ok: false,
        status: 500,
        statusText: 'Internal Server Error',
        headers: new Headers(),
        json: () =>
          new Promise((_resolve, reject) => {
            observedSignal?.addEventListener('abort', () => {
              reject(new DOMException('Body read aborted', 'AbortError'));
            });
          }),
      } as unknown as Response);
    });

    const client = new SafaiApiClient({
      baseUrl: 'https://api.safaios.test',
      getToken: () => null,
      timeoutMs: 15_000,
    });

    const pending = client.getHealth({ timeoutMs: 120 });
    const assertion = expect(pending).rejects.toMatchObject({
      name: 'ApiError',
      status: 408,
      detail: 'Request timed out after 120ms',
    });
    await vi.advanceTimersByTimeAsync(120);
    await assertion;

    expect(observedSignal?.aborted).toBe(true);
    expect(clearTimeoutSpy).toHaveBeenCalled();
  });

  it('rejects negative or non-finite timeoutMs values', async () => {
    expect(
      () =>
        new SafaiApiClient({
          baseUrl: 'https://api.safaios.test',
          getToken: () => null,
          timeoutMs: -1,
        })
    ).toThrow(RangeError);

    const client = new SafaiApiClient({
      baseUrl: 'https://api.safaios.test',
      getToken: () => null,
    });
    await expect(client.getHealth({ timeoutMs: Number.NaN })).rejects.toThrow(RangeError);
  });
});

describe('formatRelativeTime', () => {
  const now = new Date('2026-04-07T12:00:00.000Z');

  it('formats timestamps under one minute as just now', () => {
    expect(formatRelativeTime('2026-04-07T12:00:00.000Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-04-07T11:59:01.000Z', now)).toBe('just now');
  });

  it('formats exact minute, hour, and day boundaries', () => {
    expect(formatRelativeTime('2026-04-07T11:59:00.000Z', now)).toBe('1m ago');
    expect(formatRelativeTime('2026-04-07T11:55:00.000Z', now)).toBe('5m ago');
    expect(formatRelativeTime('2026-04-07T11:00:01.000Z', now)).toBe('59m ago');
    expect(formatRelativeTime('2026-04-07T11:00:00.000Z', now)).toBe('1h ago');
    expect(formatRelativeTime('2026-04-07T10:00:00.000Z', now)).toBe('2h ago');
    expect(formatRelativeTime('2026-04-06T12:00:01.000Z', now)).toBe('23h ago');
    expect(formatRelativeTime('2026-04-06T12:00:00.000Z', now)).toBe('1d ago');
    expect(formatRelativeTime('2026-04-04T12:00:00.000Z', now)).toBe('3d ago');
  });

  it('handles future timestamps without NaN', () => {
    expect(formatRelativeTime('2026-04-07T12:00:30.000Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-04-07T12:05:00.000Z', now)).toBe('in 5m');
    expect(formatRelativeTime('2026-04-07T14:00:00.000Z', now)).toBe('in 2h');
    expect(formatRelativeTime('2026-04-10T12:00:00.000Z', now)).toBe('in 3d');
  });

  it('falls back safely on empty or invalid timestamps', () => {
    expect(formatRelativeTime('', now)).toBe('Unknown time');
    expect(formatRelativeTime('   ', now)).toBe('Unknown time');
    expect(formatRelativeTime('not-a-date', now)).toBe('Unknown time');
    expect(formatRelativeTime('2026-04-07T12:00:00.000Z', new Date('invalid'))).toBe('Unknown time');
  });
});
