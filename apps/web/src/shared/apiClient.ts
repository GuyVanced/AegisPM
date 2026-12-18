export interface ProblemDetailsErrorPayload {
  type?: string;
  title: string;
  status: number;
  detail: string;
  error_code?: string;
  request_id?: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly title: string;
  readonly detail: string;
  readonly errorCode: string;
  readonly requestId: string | null;

  constructor(payload: ProblemDetailsErrorPayload) {
    super(payload.detail || payload.title);
    this.status = payload.status;
    this.title = payload.title;
    this.detail = payload.detail;
    this.errorCode = payload.error_code ?? "API_ERROR";
    this.requestId = payload.request_id ?? null;
  }
}

let csrfTokenStore: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfTokenStore = token;
}

export function getCsrfToken(): string | null {
  return csrfTokenStore;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && typeof init.body === "string") {
    headers.set("Content-Type", "application/json");
  }
  const method = (init.method ?? "GET").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && csrfTokenStore) {
    headers.set("X-CSRF-Token", csrfTokenStore);
  }

  const resp = await fetch(path, {
    ...init,
    credentials: "include",
    headers,
  });

  if (resp.status === 204) {
    return undefined as T;
  }

  const text = await resp.text();
  const parsed = text ? (JSON.parse(text) as unknown) : null;

  if (!resp.ok) {
    const p = (parsed && typeof parsed === "object" ? parsed : {}) as Partial<ProblemDetailsErrorPayload>;
    throw new ApiError({
      status: resp.status,
      title: p.title ?? resp.statusText ?? "Request failed",
      detail: p.detail ?? "An unexpected error occurred.",
      error_code: p.error_code,
      request_id: p.request_id,
    });
  }

  return parsed as T;
}
