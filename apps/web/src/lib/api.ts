/** Tiny fetch wrapper for the same-origin /api proxy. */

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public body?: unknown,
  ) {
    super(detail);
  }
}

type Options = Omit<RequestInit, "body"> & { body?: unknown; form?: FormData };

export async function api<T = unknown>(path: string, opts: Options = {}): Promise<T> {
  const { body, form, headers, ...rest } = opts;
  const init: RequestInit = {
    credentials: "same-origin",
    cache: "no-store",
    ...rest,
    headers: { Accept: "application/json", "X-Requested-With": "nida", ...(headers ?? {}) },
  };
  if (form) init.body = form;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  const res = await fetch(`/api${path}`, init);
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : res.status === 422 ? "invalid_input" : "error";
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
      const locale = window.location.pathname.split("/")[1] || "ar";
      // Full reload on purpose: clears any cached data from the previous session.
      window.location.replace(`/${locale}/login`);
    }
    throw new ApiError(res.status, detail, data);
  }
  return data as T;
}

export type Me = {
  user: { id: string; email: string; full_name: string; role: Role; is_platform_owner: boolean; locale: string | null };
  org: { id: string; name: string; locale: string; timezone: string };
};
export type Role = "owner" | "admin" | "agent" | "viewer";
export const ROLE_RANK: Record<Role, number> = { viewer: 0, agent: 1, admin: 2, owner: 3 };
