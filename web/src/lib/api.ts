/**
 * The one way the web UI talks to the MockMate API. Every request sends the sign-in cookie
 * (credentials: "include"); the cookie itself is httpOnly, so this code never sees the token.
 * Errors arrive in the team's shape, {"error", "field"}, and become an ApiError.
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly field?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/**
 * No answer the browser could read. In practice: the API is not running, the page is open on an
 * origin the API does not allow, or another program owns the API's port and refuses this origin.
 */
const UNREACHABLE = `Can't reach the MockMate API at ${API_URL}. Make sure it's running (make run) and try again.`;
/** Something answered, but not in MockMate's {"error", "field"} shape: probably another app on that port. */
const NOT_MOCKMATE = `Something other than MockMate answered at ${API_URL}. Check that nothing else is using that port.`;

function isMockMateError(body: unknown): body is { error: string; field?: string } {
  return typeof body === "object" && body !== null && typeof (body as { error?: unknown }).error === "string";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (isMockMateError(body)) throw new ApiError(response.status, body.error, body.field);
    throw new ApiError(response.status, response.status >= 500 ? "MockMate had a problem on its side. Try again in a moment." : NOT_MOCKMATE);
  }
  return body as T;
}

/** Mirrors UserOut in src/schemas/auth.py. */
export type User = { id: string; name: string; email: string };

export const authApi = {
  register: (input: { name: string; email: string; password: string }) =>
    request<User>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(input) }),
  login: (input: { email: string; password: string }) =>
    request<User>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(input) }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  /** Delete the signed-in account. The password is the confirmation; a wrong one is a 401 and deletes nothing. */
  deleteAccount: (password: string) =>
    request<void>("/api/v1/auth/me", { method: "DELETE", body: JSON.stringify({ password }) }),
  /** The signed-in user, or null when signed out. */
  me: async (): Promise<User | null> => {
    try {
      return await request<User>("/api/v1/auth/me");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return null;
      throw err;
    }
  },
};
