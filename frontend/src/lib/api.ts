/** Small JSON helpers for the REST API (brief §23). Cookies carry the session. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, String(detail));
  }
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  post: <T>(path: string, body: unknown = {}) => request<T>("POST", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

export interface Fact {
  label: string;
  value: string;
  sensitive: boolean;
}
export interface Profile {
  name: string;
  preferred_name: string;
  cause: string;
  facts: Fact[];
  style: { formality: "formal" | "casual"; length: "short" | "fuller" };
  locale: string;
}
export interface Intros {
  locale: string;
  short: string;
  standard: string;
  first_meeting: string;
}
export interface GoalTemplate {
  text: string;
  steps: string[];
}
export interface Me {
  signed_in: boolean;
  user_id: string | null;
  email: string | null;
  auth_required: boolean;
}
