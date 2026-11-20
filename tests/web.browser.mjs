import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const url = process.env.GAS_WEB_TEST_URL;
if (!url || !['localhost', '127.0.0.1', '[::1]'].includes(new URL(url).hostname))
  throw new Error('Set GAS_WEB_TEST_URL to the local scripted test server.');

const chrome = process.env.CHROME_BIN || [
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
].find(existsSync);

if (!chrome)
  throw new Error('Set CHROME_BIN to the installed Chrome or Chromium executable.');

const browser = await chromium.launch({ executablePath: chrome, headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(url);
  await page.getByRole('button', { name: 'Hablar con el asistente' }).click();
  const chat = page.frameLocator('#chat-frame');
  await chat.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  await chat.getByRole('button', { name: 'Ver mis pedidos', exact: true }).click();
  assert.match(await chat.getByLabel('Tu consulta', { exact: true }).inputValue(), /todos mis pedidos/);
  await chat.getByRole('button', { name: 'Enviar', exact: true }).click();
  await chat.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();
  assert.match(await chat.locator('#messages').innerText(), /ORD-DEMO-0001/);
  assert.match(await chat.locator('#messages').innerText(), /UYU 1\.100,00/);
  await chat.getByLabel('Tu consulta', { exact: true }).fill('Muestra el texto de prueba.');
  await chat.getByLabel('Tu consulta', { exact: true }).press('Enter');
  await chat.getByText(/<img src=x onerror=/).waitFor();
  assert.equal(await chat.locator('#messages img').count(), 0);
  const frame = page.frames().find(item => item.url().endsWith('/chat'));
  assert.equal(await frame.evaluate(() => window.injected), undefined);
  await chat.getByLabel('Tu consulta', { exact: true }).press('Escape');
  assert.equal(await page.locator('#chat-panel').isVisible(), false);
  await page.getByRole('button', { name: 'Hablar con el asistente' }).click();
  await chat.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();

  if (process.env.GAS_WEB_SCREENSHOTS) {
    await mkdir(process.env.GAS_WEB_SCREENSHOTS, { recursive: true });
    await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, 'desktop-chat.png'), fullPage: true });
  }

  await chat.getByRole('button', { name: 'Reiniciar', exact: true }).click();
  await chat.getByText('Conversación reiniciada. Tus pedidos guardados no se modificaron.').waitFor();
  assert.equal(await chat.locator('.message.user').count(), 0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url + '/chat');
  await page.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  await page.getByLabel('Tu consulta', { exact: true }).fill('Mis pedidos');
  await page.getByRole('button', { name: 'Enviar', exact: true }).click();
  await page.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();
  await page.reload();
  await page.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();

  const separate = await browser.newContext();
  const separatePage = await separate.newPage();
  await separatePage.goto(url + '/chat');
  await separatePage.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await separatePage.locator('.message.user').count(), 0);
  await separate.close();

  if (process.env.GAS_WEB_SCREENSHOTS)
    await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, 'mobile-chat.png'), fullPage: true });

  assert.deepEqual(errors, []);
  console.log('Browser PASS: embedded/full chat, real MCP history, literal text, reset, reload, session isolation and mobile layout.');
} finally {
  await browser.close();
}
