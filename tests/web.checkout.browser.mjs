import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const url = process.env.GAS_WEB_TEST_URL;
if (!url || !['localhost', '127.0.0.1', '[::1]'].includes(new URL(url).hostname))
  throw new Error('Use the isolated local checkout test server.');
const chrome = process.env.CHROME_BIN || [
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
].find(existsSync);
if (!chrome) throw new Error('Set CHROME_BIN to the installed Chrome or Chromium executable.');
const browser = await chromium.launch({ executablePath: chrome, headless: true, timeout: 45000 });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
context.setDefaultTimeout(10000);
context.setDefaultNavigationTimeout(10000);
const page = await context.newPage();
const errors = [];
page.on('pageerror', error => errors.push(error.message));
let stage = 'open checkout';
const checkpoint = value => { stage = value; console.log(`[Checkout browser] ${value}`); };
const snapshot = async name => {
  if (!process.env.GAS_WEB_SCREENSHOTS) return;
  await mkdir(process.env.GAS_WEB_SCREENSHOTS, { recursive: true });
  await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, name), fullPage: true });
};
async function post(path, action) {
  const [response] = await Promise.all([
    page.waitForResponse(response => new URL(response.url()).pathname === path && response.request().method() === 'POST'),
    action()
  ]);
  assert.equal(response.status(), 200, `${stage}: ${await response.text()}`);
  return response.json();
}
try {
  await page.goto(url);
  await page.getByRole('button', { name: 'Hablar con el asistente' }).click();
  const chat = page.frameLocator('#chat-frame');
  await chat.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  checkpoint('quote through real Strands and MCP');
  await chat.getByRole('button', { name: 'Cotizar una garrafa', exact: true }).click();
  const quoted = await post('/api/chat', () => chat.getByRole('button', { name: 'Enviar', exact: true }).click());
  assert.equal(quoted.checkout.state, 'quoted');
  await chat.getByRole('heading', { name: 'Revisa tu cotización' }).waitFor();
  assert.match(await chat.locator('#checkout-total').innerText(), /1\.100,00/);
  assert.equal(await chat.locator('#confirm-order').evaluate(button => {
    const b = button.getBoundingClientRect();
    const card = document.querySelector('#checkout').getBoundingClientRect();
    return b.top >= card.top && b.bottom <= card.bottom && b.top >= 0 && b.bottom <= innerHeight;
  }), true, 'Confirmation must be visible without scrolling quote details');
  assert.doesNotMatch(await chat.locator('#messages').innerText(), /Pedido inventado/);
  await snapshot('desktop-quote.png');
  checkpoint('chat approval is not checkout authorization');
  await chat.getByLabel('Tu consulta', { exact: true }).fill('Sí, confirma el pedido.');
  const textOnly = await post('/api/chat', () => chat.getByRole('button', { name: 'Enviar', exact: true }).click());
  assert.equal(textOnly.checkout.state, 'quoted');
  assert.equal(textOnly.checkout.receipt, null);
  checkpoint('reload quote on mobile');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url + '/chat');
  await page.getByRole('heading', { name: 'Revisa tu cotización' }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  await snapshot('mobile-quote.png');
  checkpoint('confirm with explicit button and show verified receipt');
  const confirmed = await post('/api/checkout/confirm', () => page.getByRole('button', { name: 'Confirmar pedido ficticio', exact: true }).click());
  assert.equal(confirmed.checkout.state, 'done');
  await page.getByRole('heading', { name: 'Pedido ficticio registrado' }).waitFor();
  const id = confirmed.checkout.receipt.id;
  assert.match(await page.locator('#checkout-receipt').innerText(), new RegExp(id));
  assert.equal(await page.locator('#checkout-receipt').evaluate(receipt => {
    const r = receipt.getBoundingClientRect();
    const card = document.querySelector('#checkout').getBoundingClientRect();
    return r.top >= card.top && r.bottom <= card.bottom;
  }), true, 'Receipt must stay outside the scrolling details');
  assert.equal(await page.getByRole('button', { name: 'Confirmar pedido ficticio', exact: true }).isVisible(), false);
  await page.reload();
  await page.getByRole('heading', { name: 'Pedido ficticio registrado' }).waitFor();
  await snapshot('mobile-receipt.png');
  checkpoint('separate browser has no quote or receipt');
  const separate = await browser.newContext();
  const other = await separate.newPage();
  await other.goto(url + '/chat');
  await other.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await other.locator('#checkout').isVisible(), false);
  await separate.close();
  checkpoint('discard another quote without creating an order');
  await page.getByRole('button', { name: 'Cotizar una garrafa', exact: true }).click();
  await post('/api/chat', () => page.getByRole('button', { name: 'Enviar', exact: true }).click());
  await post('/api/checkout/discard', () => page.getByRole('button', { name: 'Descartar cotización', exact: true }).click());
  await page.locator('#checkout').waitFor({ state: 'hidden' });
  assert.deepEqual(errors, []);
  console.log('Checkout browser PASS: quote, text-only non-approval, mobile review, explicit confirmation, receipt reload, isolated sessions and discard.');
} catch (error) {
  console.error(`[Checkout browser] Failed during ${stage}`);
  if (process.env.GAS_WEB_SCREENSHOTS) {
    await snapshot('checkout-failure.png').catch(() => {});
    await writeFile(join(process.env.GAS_WEB_SCREENSHOTS, 'checkout-failure.txt'), `${stage}\n${error.stack}\n`);
  }
  throw error;
} finally {
  await browser.close();
}
