import { afterEach, describe, expect, it, vi } from 'vitest';
import { SafaiApiClient } from '../apiClient';

describe('SafaiApiClient.listIncidents', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('calls /incidents with no query string when options are omitted', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    const client = new SafaiApiClient({
      baseUrl: 'http://localhost:8000',
      getToken: () => 'test-token',
    });

    await client.listIncidents();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/incidents');
  });

  it('appends limit, offset, and lifecycle_status query params when provided', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    const client = new SafaiApiClient({
      baseUrl: 'http://localhost:8000/',
      getToken: () => null,
    });

    await client.listIncidents({
      limit: 20,
      offset: 40,
      lifecycle_status: 'ASSIGNED',
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe(
      'http://localhost:8000/incidents?limit=20&offset=40&lifecycle_status=ASSIGNED'
    );
  });
});
