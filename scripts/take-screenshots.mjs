/**
 * Take the README screenshots (docs/screenshots/*.png) from a running Nomarr.
 *
 * Read-only: it logs in, opens each area, types one search and switches one
 * tab. It clicks nothing that starts a job or changes a setting.
 *
 * The pictures show the titles of the library Nomarr serves. The ones in the
 * repository show an invented library: look before you commit new ones.
 *
 * The admin password is read from stdin so it never lands in shell history,
 * process listings or logs:
 *
 *   node scripts/take-screenshots.mjs < path/to/admin-password-file
 *
 * NOMARR_URL (default http://127.0.0.1:8356) says where Nomarr is served.
 * Needs the `playwright` package and its Chromium.
 */

import { chromium } from "playwright";
import { mkdirSync } from "fs";
import { join, dirname } from "path";
import { fileURLToPath } from "url";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "docs", "screenshots");
const BASE = process.env.NOMARR_URL ?? "http://127.0.0.1:8356";

async function readPassword() {
  let text = "";
  for await (const chunk of process.stdin) text += chunk;
  return text.replace(/\r?\n$/, "");
}

async function main() {
  mkdirSync(OUT, { recursive: true });
  const login = await fetch(`${BASE}/api/web/authentication/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ password: await readPassword() }),
  });
  if (!login.ok) throw new Error(`login failed: HTTP ${login.status}`);
  const { session_token: token } = await login.json();

  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: "dark" });
  await context.addInitScript((t) => localStorage.setItem("nomarr_session_token", t), token);
  const page = await context.newPage();

  const settle = async () => {
    await page.waitForLoadState("networkidle").catch(() => {});
    await page.waitForTimeout(3000);
  };
  const shot = async (name) => {
    await page.screenshot({ path: join(OUT, `${name}.png`) });
    console.log(`${name}.png`);
  };

  await page.goto(`${BASE}/`);
  await settle();
  await shot("home");

  await page.goto(`${BASE}/explore`);
  await page.locator("canvas").first().waitFor({ timeout: 90000 }).catch(() => {});
  await settle();
  await shot("explore");

  // A search keeps the list to titles the headless browser's fonts can draw.
  await page.goto(`${BASE}/explore?tab=songs`);
  await page.getByPlaceholder(/Search songs/).fill(process.env.SCREENSHOT_SEARCH ?? "final fantasy");
  await settle();
  await shot("song");

  await page.goto(`${BASE}/playlists`);
  await settle();
  await shot("playlists");

  await page.goto(`${BASE}/curate`);
  await settle();
  await page.getByText("Formats", { exact: true }).first().click();
  await settle();
  await shot("curate");

  await page.goto(`${BASE}/research?tab=calibration`);
  await settle();
  await shot("research");

  await browser.close();
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
