import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./api-schema";
import { clearSessionToken, getSessionToken } from "./session";

/** Typed client for the Nomarr API; types are generated from the backend's OpenAPI schema. */
export const api = createClient<paths>({ baseUrl: "" });

/**
 * Forget the session and load the sign-in page afresh: a full load, so nothing of the library
 * stays in this page's memory.
 */
export function leave(): void {
  clearSessionToken();
  window.location.assign("/login");
}

const auth: Middleware = {
  onRequest({ request }) {
    const token = getSessionToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401 && getSessionToken()) leave();
    return response;
  },
};
api.use(auth);

/** End the session on the server and here. Without an answer from the server this browser still forgets it. */
export async function signOut(): Promise<void> {
  try {
    await api.POST("/api/web/authentication/logout");
  } catch {
    // Nomarr cannot be reached: the session ends there by itself when it expires.
  }
  leave();
}

/** The message of a failed response: the server's detail text, or a plain sentence for the library-busy conflict. */
export function errorText(error: unknown, response: Response): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if ((detail as { code?: string } | undefined)?.code === "LIBRARY_OPERATION_CONFLICT")
    return "This library is busy: a scan or tag write is running or unfinished. Try again once it's done.";
  return `Request failed (${response.status})`;
}

/** Unwrap an openapi-fetch result, throwing the server's detail message on error. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined)
    throw new Error(errorText(result.error, result.response));
  return result.data;
}
