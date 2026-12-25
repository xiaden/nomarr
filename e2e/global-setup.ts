import { request, type FullConfig } from '@playwright/test';

/**
 * A fresh Nomarr signs no one in with the password it generated: it asks for a new one first.
 * Do that once here, so every test signs in with a password that works. A stack whose password
 * a person already chose is left alone.
 */
export default async function globalSetup(config: FullConfig): Promise<void> {
  const generated = process.env.E2E_WEB_PASSWORD;
  if (!generated) return; // fixtures/auth.ts says what is missing
  const chosen = `${generated}-e2e`;
  const api = await request.newContext({ baseURL: config.projects[0].use.baseURL });
  try {
    const login = await api.post('/api/web/authentication/login', { data: { password: generated } });
    if (login.ok()) return;
    if (login.status() === 409) {
      const change = await api.post('/api/web/authentication/password', {
        data: { current_password: generated, new_password: chosen },
      });
      if (!change.ok()) throw new Error(`Choosing a password failed: HTTP ${change.status()} ${await change.text()}`);
    }
    // 403: an earlier run against this stack already chose it.
    process.env.E2E_WEB_PASSWORD = chosen;
  } finally {
    await api.dispose();
  }
}
