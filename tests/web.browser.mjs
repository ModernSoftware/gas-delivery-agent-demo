import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir, writeFile } from 'node:fs/promises';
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

let stage = 'launch Chrome';
function checkpoint(name) {
  stage = name;
  console.log(`[Browser] ${name}`);
}

checkpoint(stage);
// Cold browser startup on a shared CI runner can exceed 15 seconds before any page
// opens. Keep action/navigation limits at 10 seconds and the outer watchdog at 90.
const browser = await chromium.launch({ executablePath: chrome, headless: true, timeout: 45000 });
let context;
let page;
try {
  context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  context.setDefaultTimeout(10000);
  context.setDefaultNavigationTimeout(10000);
  if (process.env.GAS_WEB_SCREENSHOTS)
    await context.tracing.start({ screenshots: true, snapshots: true });
  page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));

  async function submit(action) {
    // Observe the actual request before waiting for reply text, so an HTTP failure
    // reports its status instead of waiting until the Python watchdog kills Node.
    const [response] = await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === '/api/chat'
        && response.request().method() === 'POST'),
      action()
    ]);
    assert.equal(response.status(), 200, `Chat request failed during ${stage}`);
  }

  checkpoint('open landing and embedded session');
  await page.goto(url);
  await page.getByRole('button', { name: 'Hablar con el asistente' }).click();
  const chat = page.frameLocator('#chat-frame');
  await chat.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  checkpoint('retrieve seven orders through MCP');
  await chat.getByRole('button', { name: 'Ver mis pedidos', exact: true }).click();
  assert.match(await chat.getByLabel('Tu consulta', { exact: true }).inputValue(), /todos mis pedidos/);
  await submit(() => chat.getByRole('button', { name: 'Enviar', exact: true }).click());
  await chat.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();
  assert.match(await chat.locator('#messages').innerText(), /ORD-DEMO-0001/);
  assert.match(await chat.locator('#messages').innerText(), /UYU 1\.100,00/);
  checkpoint('render untrusted text literally');
  await chat.getByLabel('Tu consulta', { exact: true }).fill('<img src=x onerror="window.injected=true"> texto literal');
  await submit(() => chat.getByLabel('Tu consulta', { exact: true }).press('Enter'));
  await chat.getByText(/<img src=x onerror=/).waitFor();
  await chat.getByText(/No obtuve datos verificados/).waitFor();
  assert.doesNotMatch(await chat.locator('.message.assistant').last().innerText(), /<img/);
  assert.equal(await chat.locator('#messages img').count(), 0);
  const frame = page.frames().find(item => item.url().endsWith('/chat'));
  assert.equal(await frame.evaluate(() => window.injected), undefined);
  checkpoint('close and reopen the embedded panel');
  await chat.getByLabel('Tu consulta', { exact: true }).press('Escape');
  // Escape is forwarded through postMessage; the parent handles it asynchronously.
  await page.locator('#chat-panel').waitFor({ state: 'hidden' });
  await page.getByRole('button', { name: 'Hablar con el asistente' }).click();
  await chat.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();

  if (process.env.GAS_WEB_SCREENSHOTS) {
    checkpoint('capture desktop screenshot');
    await mkdir(process.env.GAS_WEB_SCREENSHOTS, { recursive: true });
    await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, 'desktop-chat.png'), fullPage: true, timeout: 10000 });
  }

  checkpoint('reset and open mobile chat');
  await chat.getByRole('button', { name: 'Reiniciar', exact: true }).click();
  await chat.getByText('Conversación reiniciada. Tus pedidos guardados no se modificaron.').waitFor();
  assert.equal(await chat.locator('.message.user').count(), 0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url + '/chat');
  await page.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  await page.getByLabel('Tu consulta', { exact: true }).fill('Mis pedidos');
  await submit(() => page.getByRole('button', { name: 'Enviar', exact: true }).click());
  await page.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();
  checkpoint('reload and verify separate browser isolation');
  await page.reload();
  await page.getByText(/Historial completo de tus pedidos: 7 pedidos/).waitFor();

  const separate = await browser.newContext();
  separate.setDefaultTimeout(10000);
  separate.setDefaultNavigationTimeout(10000);
  const separatePage = await separate.newPage();
  await separatePage.goto(url + '/chat');
  await separatePage.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await separatePage.locator('.message.user').count(), 0);
  await separate.close();

  if (process.env.GAS_WEB_SCREENSHOTS) {
    checkpoint('capture mobile screenshot');
    await page.screenshot({ path: join(process.env.GAS_WEB_SCREENSHOTS, 'mobile-chat.png'), fullPage: true, timeout: 10000 });
    await context.tracing.stop();
  }

  assert.deepEqual(errors, []);
  console.log('Browser PASS: embedded/full chat, real MCP history, literal text, reset, reload, session isolation and mobile layout.');
} catch (error) {
  console.error(`[Browser] Failed during: ${stage}`);
  if (process.env.GAS_WEB_SCREENSHOTS) {
    const directory = process.env.GAS_WEB_SCREENSHOTS;
    await mkdir(directory, { recursive: true });
    await writeFile(join(directory, 'failure.txt'), `Stage: ${stage}\n${error.stack || error}\n`);
    await page?.screenshot({ path: join(directory, 'failure.png'), timeout: 5000 }).catch(() => {});
    await context?.tracing.stop({ path: join(directory, 'failure-trace.zip') }).catch(() => {});
  }
  throw error;
} finally {
  await browser.close();
}
