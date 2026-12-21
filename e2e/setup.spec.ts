import { execSync } from 'child_process';
import path from 'path';

import { type Page } from '@playwright/test';

import { authenticatedApiJson, authenticatedApiRequest } from './fixtures/api-helpers';
import { expect, login, test } from './fixtures/auth';

/**
 * The happy path from docs/dev/ui-design.md: pick a folder, choose whether
 * Nomarr may write tags, and analysis starts on its own. Then the library's
 * watch mode is changed from the Pipeline area.
 *
 * The fixture library is tests/fixtures/library/good in this checkout (the
 * production image carries no tests/). It is streamed into the container under
 * the library root (E2E_LIBRARY_ROOT, default /media) so the folder picker can
 * reach it, owned by the container's own user. Needs the Docker CLI for that.
 */

const LIBRARY_NAME = 'Playwright fixture';
const FOLDER = 'e2e-fixture-good';
const LIBRARY_ROOT = process.env.E2E_LIBRARY_ROOT ?? '/media';
const CONTAINER = process.env.NOMARR_CONTAINER_NAME ?? 'nomarr';
const FIXTURE = path.resolve(__dirname, '..', 'tests', 'fixtures', 'library', 'good');

interface Library {
  library_id: string;
  name: string;
  watch_mode: string;
}

function dockerExec(command: string): void {
  execSync(`docker exec ${CONTAINER} sh -c '${command}'`, { stdio: 'pipe', timeout: 30000 });
}

function copyFixtureIn(): void {
  const target = `${LIBRARY_ROOT}/${FOLDER}`;
  execSync(
    `tar -C '${FIXTURE}' -cf - . | docker exec -i ${CONTAINER} sh -c 'rm -rf ${target} && mkdir -p ${target} && tar -xf - -C ${target}'`,
    { stdio: 'pipe', timeout: 30000 },
  );
}

function dockerAvailable(): boolean {
  try {
    execSync(`docker inspect ${CONTAINER}`, { stdio: 'pipe', timeout: 5000 });
    return true;
  } catch {
    return false;
  }
}

async function fixtureLibrary(page: Page): Promise<Library | undefined> {
  const { libraries } = await authenticatedApiJson<{ libraries: Library[] }>(page, '/api/web/library');
  return libraries.find(library => library.name === LIBRARY_NAME);
}

async function removeFixtureLibrary(page: Page): Promise<void> {
  const existing = await fixtureLibrary(page);
  if (existing) {
    const response = await authenticatedApiRequest(page, `/api/web/library/${existing.library_id}`, { method: 'DELETE' });
    expect(response.ok(), 'removing the fixture library').toBe(true);
  }
}

test.describe.serial('First-run setup', () => {
  test.skip(!dockerAvailable(), `Docker CLI cannot reach container ${CONTAINER}`);

  test.beforeAll(() => {
    copyFixtureIn();
  });

  test.afterAll(async ({ browser }) => {
    const page = await browser.newPage();
    await login(page);
    await removeFixtureLibrary(page);
    await page.close();
    dockerExec(`rm -rf ${LIBRARY_ROOT}/${FOLDER}`);
  });

  test('adding a library through Setup starts analysis', async ({ authenticatedPage: page }) => {
    await removeFixtureLibrary(page);
    await page.goto('/pipeline');
    await page.getByRole('button', { name: 'Add library' }).click();
    const dialog = page.getByRole('dialog');

    await dialog.getByRole('button', { name: FOLDER }).click();
    await expect(dialog.getByText(`music/${FOLDER}`)).toBeVisible();
    await dialog.getByRole('textbox').fill(LIBRARY_NAME);
    await dialog.getByRole('button', { name: 'Next' }).click();
    await dialog.getByText('No — keep my files untouched').click();
    await dialog.getByRole('button', { name: 'Next' }).click();
    await dialog.getByRole('button', { name: 'Start' }).click();
    await expect(dialog).toBeHidden({ timeout: 15000 });

    const library = await fixtureLibrary(page);
    expect(library, 'the new library exists').toBeDefined();

    // The status stream moves the library past "Not scanned yet" once the scan starts.
    const card = page.locator('section, div').filter({ hasText: LIBRARY_NAME }).first();
    await expect(card).toBeVisible();
    await expect(card).not.toContainText('Not scanned yet', { timeout: 30000 });
  });

  test('watch mode changes from the Pipeline area', async ({ authenticatedPage: page }) => {
    await page.goto('/pipeline');
    const library = await fixtureLibrary(page);
    expect(library).toBeDefined();

    for (const mode of ['event', 'poll'] as const) {
      await page.getByRole('switch', { name: 'Expert mode' }).check().catch(() => undefined);
      const card = page.locator('section, div').filter({ hasText: LIBRARY_NAME }).filter({ hasText: 'Watch for changes' }).last();
      await card.getByRole('button', { name: mode, exact: true }).click();
      await expect.poll(async () => (await fixtureLibrary(page))?.watch_mode, { timeout: 10000 }).toBe(mode);
    }
  });
});
