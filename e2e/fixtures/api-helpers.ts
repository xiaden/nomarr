import { type APIResponse, Page, expect } from '@playwright/test';

/** Authenticated API calls that reuse the browser session's token. */

const DEFAULT_API_TIMEOUT_MS = 30000;

type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'DELETE';

async function getSessionToken(page: Page): Promise<string> {
  const sessionToken = await page.evaluate(() => window.localStorage.getItem('nomarr_session_token'));

  if (!sessionToken) {
    throw new Error('Missing Nomarr session token in localStorage. Call login(page) before using authenticated API helpers.');
  }

  return sessionToken;
}

export async function authenticatedApiRequest(
  page: Page,
  path: string,
  options: { method?: HttpMethod; data?: unknown } = {},
): Promise<APIResponse> {
  const sessionToken = await getSessionToken(page);
  const method = options.method ?? 'GET';

  const headers: Record<string, string> = {
    Authorization: `Bearer ${sessionToken}`,
  };

  if (options.data !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  return page.request.fetch(path, {
    method,
    headers,
    data: options.data,
    timeout: DEFAULT_API_TIMEOUT_MS,
  });
}

export async function authenticatedApiJson<T>(
  page: Page,
  path: string,
  options: { method?: HttpMethod; data?: unknown } = {},
): Promise<T> {
  const method = options.method ?? 'GET';
  const response = await authenticatedApiRequest(page, path, options);
  const responseText = await response.text();

  expect(
    response.ok(),
    `Expected ${method} ${path} to succeed, got ${response.status()} ${responseText}`,
  ).toBe(true);

  if (!responseText.trim()) {
    return undefined as T;
  }

  return JSON.parse(responseText) as T;
}
