import {
  AuditLogEntry,
  DetectionResponse,
  IncidentRecord,
  IncidentStatus,
  SafaiCoinAccount,
  UserRole,
} from './contracts';

export const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;

export interface ApiClientConfig {
  baseUrl: string;
  getToken: () => string | null;
  timeoutMs?: number;
}

export interface ApiRequestOptions {
  timeoutMs?: number;
  signal?: AbortSignal;
}

export interface ListIncidentsOptions extends ApiRequestOptions {
  limit?: number;
  offset?: number;
  lifecycle_status?: IncidentStatus;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly requestId?: string;

  constructor(status: number, detail: string, requestId?: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    if (requestId) {
      this.requestId = requestId;
    }
  }
}

function formatErrorDetail(rawDetail: unknown, fallback: string): string {
  if (typeof rawDetail === 'string' && rawDetail.trim()) {
    return rawDetail.trim();
  }
  if (Array.isArray(rawDetail) && rawDetail.length > 0) {
    const parts = rawDetail
      .map((item) => {
        if (typeof item === 'string') return item.trim();
        if (item && typeof item === 'object') {
          const record = item as { loc?: unknown[]; msg?: unknown };
          const msg = typeof record.msg === 'string' ? record.msg.trim() : '';
          const loc = Array.isArray(record.loc)
            ? record.loc.map((segment) => String(segment)).join('.')
            : '';
          if (loc && msg) return `${loc}: ${msg}`;
          if (msg) return msg;
        }
        return '';
      })
      .filter(Boolean);
    if (parts.length > 0) {
      return parts.join('; ');
    }
  }
  if (rawDetail && typeof rawDetail === 'object') {
    const message = (rawDetail as { message?: unknown }).message;
    if (typeof message === 'string' && message.trim()) {
      return message.trim();
    }
  }
  return fallback;
}

export function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function validateTimeoutMs(timeoutMs: number): number {
  if (!Number.isFinite(timeoutMs) || timeoutMs < 0) {
    throw new RangeError(`timeoutMs must be a non-negative finite number, got ${timeoutMs}`);
  }
  return timeoutMs;
}

export class SafaiApiClient {
  private readonly baseUrl: string;
  private readonly getToken: () => string | null;
  private readonly timeoutMs: number;

  constructor(config: ApiClientConfig) {
    this.baseUrl = config.baseUrl.replace(/\/$/, '');
    this.getToken = config.getToken;
    this.timeoutMs = validateTimeoutMs(config.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS);
  }

  private async request<T>(
    path: string,
    options: RequestInit & { idempotent?: boolean; timeoutMs?: number } = {}
  ): Promise<T> {
    const { idempotent, timeoutMs, signal: externalSignal, ...fetchOptions } = options;
    const headers = new Headers(fetchOptions.headers);
    const token = this.getToken();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    if (idempotent) {
      headers.set('Idempotency-Key', createIdempotencyKey());
    }
    if (fetchOptions.body && !(fetchOptions.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const effectiveTimeoutMs = validateTimeoutMs(timeoutMs ?? this.timeoutMs);
    const controller = new AbortController();
    let timedOut = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const onExternalAbort = () => {
      controller.abort(externalSignal?.reason);
    };

    if (externalSignal) {
      if (externalSignal.aborted) {
        controller.abort(externalSignal.reason);
      } else {
        externalSignal.addEventListener('abort', onExternalAbort, { once: true });
      }
    }

    if (effectiveTimeoutMs > 0) {
      timer = setTimeout(() => {
        if (controller.signal.aborted) return;
        timedOut = true;
        controller.abort();
      }, effectiveTimeoutMs);
    }

    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, {
        ...fetchOptions,
        headers,
        signal: controller.signal,
      });

      if (!response.ok) {
        const fallback = response.statusText?.trim() || `Request failed with status ${response.status}`;
        let detail = fallback;
        let requestId = response.headers?.get('x-request-id') ?? undefined;
        try {
          const errBody = (await response.json()) as { detail?: unknown; request_id?: unknown };
          detail = formatErrorDetail(errBody?.detail, fallback);
          if (!requestId && typeof errBody?.request_id === 'string' && errBody.request_id.trim()) {
            requestId = errBody.request_id.trim();
          }
        } catch (parseErr) {
          if (timedOut) {
            throw new ApiError(408, `Request timed out after ${effectiveTimeoutMs}ms`);
          }
          if (externalSignal?.aborted) {
            throw parseErr;
          }
          // Fallback to HTTP status text when error body is non-JSON.
        }
        throw new ApiError(response.status, detail, requestId);
      }

      return (await response.json()) as T;
    } catch (err) {
      if (timedOut) {
        throw new ApiError(408, `Request timed out after ${effectiveTimeoutMs}ms`);
      }
      throw err;
    } finally {
      if (timer !== undefined) {
        clearTimeout(timer);
      }
      if (externalSignal) {
        externalSignal.removeEventListener('abort', onExternalAbort);
      }
    }
  }

  getHealth(requestOptions?: ApiRequestOptions): Promise<{ status: string; version: string }> {
    return this.request('/health', requestOptions);
  }

  listIncidents(options?: ListIncidentsOptions): Promise<IncidentRecord[]> {
    const { limit, offset, lifecycle_status, ...requestOptions } = options ?? {};
    const params = new URLSearchParams();
    if (limit !== undefined) {
      params.set('limit', String(limit));
    }
    if (offset !== undefined) {
      params.set('offset', String(offset));
    }
    if (lifecycle_status !== undefined) {
      params.set('lifecycle_status', lifecycle_status);
    }
    const query = params.toString();
    return this.request(query ? `/incidents?${query}` : '/incidents', requestOptions);
  }

  getIncident(id: string, requestOptions?: ApiRequestOptions): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(id)}`, requestOptions);
  }

  createDraft(
    payload: {
      title: string;
      description: string;
      latitude: number;
      longitude: number;
      location_label: string;
    },
    requestOptions?: ApiRequestOptions
  ): Promise<IncidentRecord> {
    return this.request('/incidents/drafts', {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify(payload),
      idempotent: true,
    });
  }

  analyzeDraft(
    draftId: string,
    file: File,
    requestOptions?: ApiRequestOptions
  ): Promise<DetectionResponse> {
    const formData = new FormData();
    formData.append('draft_id', draftId);
    formData.append('file', file);
    return this.request('/incidents/drafts/analyze', {
      ...requestOptions,
      method: 'POST',
      body: formData,
    });
  }

  submitIncident(id: string, requestOptions?: ApiRequestOptions): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(id)}/submit`, {
      ...requestOptions,
      method: 'POST',
      idempotent: true,
    });
  }

  assignDriver(
    incidentId: string,
    driverId: string,
    requestOptions?: ApiRequestOptions
  ): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/assign`, {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify({ driver_id: driverId }),
      idempotent: true,
    });
  }

  acceptAssignment(incidentId: string, requestOptions?: ApiRequestOptions): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/assignment/accept`, {
      ...requestOptions,
      method: 'POST',
      idempotent: true,
    });
  }

  startCleanup(incidentId: string, requestOptions?: ApiRequestOptions): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/assignment/start`, {
      ...requestOptions,
      method: 'POST',
      idempotent: true,
    });
  }

  submitCleanupEvidence(
    incidentId: string,
    payload: { statement: string; media_url: string },
    requestOptions?: ApiRequestOptions
  ): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/evidence`, {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify(payload),
      idempotent: true,
    });
  }

  citizenVerify(
    incidentId: string,
    decision: 'APPROVE' | 'DENY',
    comment?: string,
    requestOptions?: ApiRequestOptions
  ): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/verify`, {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify({ decision, comment }),
      idempotent: true,
    });
  }

  adminVerify(
    incidentId: string,
    decision: 'APPROVE' | 'REJECT',
    reason?: string,
    requestOptions?: ApiRequestOptions
  ): Promise<IncidentRecord> {
    return this.request(`/incidents/${encodeURIComponent(incidentId)}/admin-verify`, {
      ...requestOptions,
      method: 'POST',
      body: JSON.stringify({ decision, reason }),
      idempotent: true,
    });
  }

  getMyLedger(requestOptions?: ApiRequestOptions): Promise<SafaiCoinAccount> {
    return this.request('/ledger/me', requestOptions);
  }

  getAuditLogs(requestOptions?: ApiRequestOptions): Promise<AuditLogEntry[]> {
    return this.request('/audit-logs', requestOptions);
  }

  getCurrentActor(
    requestOptions?: ApiRequestOptions
  ): Promise<{ user_id: string; role: UserRole; display_name: string }> {
    return this.request('/auth/me', requestOptions);
  }
}

