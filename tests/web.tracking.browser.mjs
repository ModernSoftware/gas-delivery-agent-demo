import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { chromium } from 'playwright-core';

const url = process.env.GAS_WEB_TEST_URL;
if (!url || !['localhost', '127.0.0.1', '[::1]'].includes(new URL(url).hostname))
  throw new Error('Use the isolated local tracking test server.');
const chrome = process.env.CHROME_BIN || [
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
].find(existsSync);
if (!chrome) throw new Error('Set CHROME_BIN to the installed Chrome executable.');
const browser = await chromium.launch({ executablePath: chrome, headless: true, timeout: 45000 });
const context = await browser.newContext({ viewport: { width: 1280, height: 1000 } });
context.setDefaultTimeout(10000);
const page = await context.newPage();
const errors = [], external = [];
page.on('pageerror', error => errors.push(error.message));
page.on('request', request => { if (new URL(request.url()).origin !== new URL(url).origin) external.push(request.url()); });
const simulate = (command, count = 1) => new Promise((resolve, reject) => {
  const child = execFile(process.env.CHECKOUT_PYTHON, ['tests/support/simulate-test.py'],
    { timeout: 20000 }, error => error ? reject(error) : resolve());
  child.stdin.end(JSON.stringify({ command, count }));
});
const snapshot = async name => {
  if (!process.env.GAS_WEB_SCREENSHOTS) return;
  await mkdir(process.env.GAS_WEB_SCREENSHOTS, { recursive: true });
  await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, name), fullPage: true });
};
try {
  await page.goto(url + '/tracking?reference=' + process.env.GAS_TRACKING_ORDER);
  await page.locator('#tracking-title').getByText(/En reparto/).waitFor();
  await page.getByText('Datos verificados mediante MCP. Sin llamadas al modelo.', { exact: true }).waitFor();
  assert.equal(await page.locator('#tracking-map').isVisible(), true);
  assert.match(await page.locator('#tracking-arrival').innerText(), /No es una ETA real/);
  const position = await page.locator('#driver-position').getAttribute('cx');
  await snapshot('desktop-tracking.png');
  await simulate('step', 2);
  await page.waitForFunction(previous => document.querySelector('#driver-position')?.getAttribute('cx') !== previous, position);
  await page.getByRole('button', { name: 'Reproducir ruta guardada' }).click();
  await page.getByText('Reproducción visual de la ruta guardada. No cambia la entrega ni el reloj.', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Ver estado actual', exact: true }).click();
  await simulate('step', 5);
  await page.locator('#tracking-title').getByText(/Entregado/).waitFor();
  await page.reload();
  await page.locator('#tracking-title').getByText(/Entregado/).waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await snapshot('mobile-tracking-delivered.png');
  await page.getByLabel('Número de pedido o seguimiento').fill('ORD-DEMO-0002');
  await page.getByRole('button', { name: 'Ver seguimiento', exact: true }).click();
  await page.getByText('No se encontró ese pedido entre tus pedidos.', { exact: true }).waitFor();
  assert.equal(await page.locator('#tracking-result').isVisible(), false);
  // A failed ownership lookup must never retain a previous map as if it belonged to this reference.
  await page.getByLabel('Número de pedido o seguimiento').fill('ORD-DEMO-0025');
  await page.getByRole('button', { name: 'Ver seguimiento', exact: true }).click();
  await page.getByText('Este pedido histórico no tiene ruta simulada. Su estado guardado no se modifica.', { exact: true }).waitFor();
  assert.equal(await page.locator('#tracking-map-panel').isVisible(), false);
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('Tracking browser: polling movement, replay, delivery, reload, mobile, ownership and historical fallback passed.');
} finally {
  await browser.close();
}
