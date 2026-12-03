import type {
  ActionKey,
  ActionResult,
  Board,
  ExceptionRow,
  Me,
  NotificationRow,
  Reference,
  TrackerState,
} from './types';

const PERSONA_KEY = 'asc-obl-demo-user';

export const personaStore = {
  get: () => localStorage.getItem(PERSONA_KEY),
  set: (email: string | null) =>
    email ? localStorage.setItem(PERSONA_KEY, email) : localStorage.removeItem(PERSONA_KEY),
};

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  const persona = personaStore.get();
  if (persona) headers['X-Demo-User'] = persona;
  const res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as object) } });
  if (!res.ok) {
    let message = res.statusText;
    let code: string | undefined;
    try {
      const body = await res.json();
      const detail = body.detail;
      message = typeof detail === 'string' ? detail : detail?.message ?? message;
      code = typeof detail === 'object' ? detail?.code : undefined;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, message, code);
  }
  return res.json() as Promise<T>;
}

const qs = (params: Record<string, string | number | null | undefined>) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v != null && v !== '' && q.set(k, String(v)));
  const s = q.toString();
  return s ? `?${s}` : '';
};

export const api = {
  me: () => request<Me>('/api/me'),
  state: (facility: string, asOf: string | null) =>
    request<TrackerState>(`/api/state${qs({ facility, as_of: asOf })}`),
  act: (facility: string, action: ActionKey, asOf: string | null, confirmed = false, explanation?: string) =>
    request<ActionResult>('/api/actions', {
      method: 'POST',
      body: JSON.stringify({ facility, action, confirmed, explanation, as_of: asOf }),
    }),
  signoff: (facility: string, comment: string, asOf: string | null, confirmed = false) =>
    request<ActionResult>('/api/signoff', {
      method: 'POST',
      body: JSON.stringify({ facility, comment, confirmed, as_of: asOf }),
    }),
  board: (asOf: string | null) => request<Board>(`/api/board${qs({ as_of: asOf })}`),
  exceptions: (facility: string | null, asOf: string | null) =>
    request<ExceptionRow[]>(`/api/exceptions${qs({ facility, days: 30, as_of: asOf })}`),
  notifications: (facility: string) =>
    request<NotificationRow[]>(`/api/notifications${qs({ facility })}`),
  reference: () => request<Reference>('/api/reference'),
  reset: (facility: string, asOf: string | null) =>
    request<{ ok: boolean; state: TrackerState }>('/api/demo/reset', {
      method: 'POST',
      body: JSON.stringify({ facility, as_of: asOf }),
    }),
};
