/** Typed client for the local backend (docs/07). Sends the per-launch bearer token; turns the error envelope into
 * ApiError so screens can show the backend's code, message and request id. */

export interface Connection {
  base_url: string;
  token: string;
  data_dir: string;
  data_dir_is_default: boolean;
}

export interface ErrorEnvelope {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | undefined;

  constructor(status: number, envelope: ErrorEnvelope) {
    super(envelope.message);
    this.name = "ApiError";
    this.status = status;
    this.code = envelope.code;
    this.details = envelope.details ?? {};
    this.requestId = envelope.request_id;
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>;

export interface ApiClient {
  get<T>(path: string, query?: Query): Promise<T>;
  post<T>(path: string, body?: unknown): Promise<T>;
  patch<T>(path: string, body: unknown): Promise<T>;
}

export function createApiClient(connection: Connection, fetcher: typeof fetch = fetch): ApiClient {
  async function request<T>(method: string, path: string, query?: Query, body?: unknown): Promise<T> {
    const url = new URL(`/api/v1${path}`, connection.base_url);
    for (const [key, value] of Object.entries(query ?? {})) {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
    }
    const headers: Record<string, string> = { Authorization: `Bearer ${connection.token}` };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    let response: Response;
    try {
      response = await fetcher(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    } catch {
      throw new ApiError(0, { code: "backend_unreachable", message: "The local backend is not responding." });
    }
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      const envelope = isEnvelope(payload)
        ? payload
        : { code: "http_error", message: `The backend answered ${response.status}.` };
      throw new ApiError(response.status, envelope);
    }
    return payload as T;
  }

  return {
    get: (path, query) => request("GET", path, query),
    post: (path, body) => request("POST", path, undefined, body ?? {}),
    patch: (path, body) => request("PATCH", path, undefined, body),
  };
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  return typeof value === "object" && value !== null && typeof (value as ErrorEnvelope).code === "string"
    && typeof (value as ErrorEnvelope).message === "string";
}
