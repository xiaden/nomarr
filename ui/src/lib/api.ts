import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./api-schema";
import { clearSessionToken, getSessionToken } from "./session";

/** Typed client for the Nomarr API; types are generated from the backend's OpenAPI schema. */
export const api = createClient<paths>({ baseUrl: "" });

const auth: Middleware = {
  onRequest({ request }) {
    const token = getSessionToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401 && getSessionToken()) {
      clearSessionToken();
      window.location.assign("/login");
    }
    return response;
  },
};
api.use(auth);

/** Unwrap an openapi-fetch result, throwing the server's detail message on error. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    const detail = (result.error as { detail?: unknown } | undefined)?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${result.response.status})`);
  }
  return result.data;
}
