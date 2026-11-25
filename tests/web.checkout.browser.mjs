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
async function assertConversationLayout(surface) {
  const layout = await surface.locator('#thread').evaluate(thread => {
    const replies = document.querySelectorAll('.message.assistant');
    const last = replies[replies.length - 1].getBoundingClientRect();
    const t = thread.getBoundingClientRect();
    const composer = document.querySelector('#chat-form').getBoundingClientRect();
    const card = document.querySelector('#checkout');
    return {
      pageOverflow: document.documentElement.scrollHeight > innerHeight + 1,
      composerVisible: composer.top >= t.bottom && composer.bottom <= innerHeight + 1,
      replyVisible: last.bottom > t.top && last.bottom <= t.bottom + 1,
      cardBeforeReply: Boolean(card.compareDocumentPosition(replies[replies.length - 1]) & Node.DOCUMENT_POSITION_FOLLOWING),
      receiptCollapsed: document.querySelector('#checkout-body').hidden,
      threadHeight: t.height
    };
  });
  assert.equal(layout.pageOverflow, false, 'The iframe/page must not acquire a second vertical scrollbar');
  assert.equal(layout.composerVisible, true, 'The composer must remain visible');
  assert.equal(layout.replyVisible, true, 'The latest reply must scroll into the conversation viewport');
  assert.equal(layout.cardBeforeReply, true, 'The receipt must stay before later replies');
  assert.equal(layout.receiptCollapsed, true, 'A completed receipt must not reserve an expanded panel');
  assert.ok(layout.threadHeight >= 180, `Conversation needs usable height: ${layout.threadHeight}`);
}

async function history(surface) {
  await surface.getByLabel('Tu consulta', { exact: true }).fill('Muéstrame todos mis pedidos anteriores.');
  const data = await post('/api/chat', () => surface.getByRole('button', { name: 'Enviar', exact: true }).click());
  assert.match(data.reply, /Historial completo de tus pedidos: 8 pedidos/);
  await surface.locator('.message.assistant').last().getByText(/Historial completo/).waitFor();
  await assertConversationLayout(surface);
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
    const thread = document.querySelector('#thread').getBoundingClientRect();
    return b.top >= card.top && b.bottom <= card.bottom && b.top >= thread.top && b.bottom <= thread.bottom;
  }), true, 'Confirmation must be reachable in the conversation scroll area');
  assert.doesNotMatch(await chat.locator('#messages').innerText(), /Pedido inventado/);
  await snapshot('desktop-quote.png');
  checkpoint('chat approval is not checkout authorization');
  await chat.getByLabel('Tu consulta', { exact: true }).fill('Sí, confirma el pedido.');
  const textOnly = await post('/api/chat', () => chat.getByRole('button', { name: 'Enviar', exact: true }).click());
  assert.equal(textOnly.checkout.state, 'quoted');
  assert.equal(textOnly.checkout.receipt, null);
  await chat.getByRole('button', { name: 'Revisar cotización pendiente', exact: true }).click();
  checkpoint('retain recovery action after a lost confirmation response');
  const unknown = await post('/api/checkout/confirm', () => chat.getByRole('button', { name: 'Confirmar pedido ficticio', exact: true }).click());
  assert.equal(unknown.checkout.state, 'submitted');
  assert.equal(await chat.getByLabel('Tu consulta', { exact: true }).isDisabled(), true);
  assert.equal(await chat.getByRole('button', { name: 'Reiniciar', exact: true }).isDisabled(), true);
  await chat.getByRole('button', { name: 'Revisar solicitud por recuperar', exact: true }).click();
  checkpoint('recover the same order and collapse the completed receipt');
  const confirmed = await post('/api/checkout/confirm', () => chat.getByRole('button', { name: 'Recuperar solicitud confirmada', exact: true }).click());
  assert.equal(confirmed.checkout.state, 'done');
  await chat.getByRole('heading', { name: 'Pedido ficticio registrado' }).waitFor();
  const id = confirmed.checkout.receipt.id;
  assert.match(await chat.locator('#checkout-receipt').innerText(), new RegExp(id));
  assert.equal(await chat.locator('#checkout-body').isVisible(), false);
  assert.equal(await chat.getByRole('button', { name: 'Confirmar pedido ficticio', exact: true }).isVisible(), false);
  await snapshot('desktop-receipt.png');
  checkpoint('show eight-order history below the receipt in the embedded chat');
  await history(chat);
  await snapshot('desktop-history-after-checkout.png');
  checkpoint('restore timeline and collapsed receipt on mobile');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url + '/chat');
  await page.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  await assertConversationLayout(page);
  await page.getByRole('button', { name: 'Ver detalles del pedido', exact: true }).click();
  assert.equal(await page.locator('#checkout-body').isVisible(), true);
  assert.doesNotMatch(await page.locator('#checkout-body').innerText(), /Vence:/);
  checkpoint('a new question collapses expanded details and keeps the latest reply visible');
  await history(page);
  await page.reload();
  await page.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  await assertConversationLayout(page);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  await snapshot('mobile-history-after-checkout.png');
  checkpoint('separate browser has no quote or receipt');
  const separate = await browser.newContext();
  const other = await separate.newPage();
  await other.goto(url + '/chat');
  await other.getByText('Ana Demo · CLI-DEMO-0001', { exact: true }).waitFor();
  assert.equal(await other.locator('#checkout').isVisible(), false);
  await separate.close();
  checkpoint('reload and discard another pending quote without creating an order');
  await page.getByRole('button', { name: 'Cotizar una garrafa', exact: true }).click();
  await post('/api/chat', () => page.getByRole('button', { name: 'Enviar', exact: true }).click());
  await page.reload();
  await page.getByRole('button', { name: 'Revisar cotización pendiente', exact: true }).click();
  await snapshot('mobile-quote.png');
  await post('/api/checkout/discard', () => page.getByRole('button', { name: 'Descartar cotización', exact: true }).click());
  await page.locator('#checkout').waitFor({ state: 'hidden' });
  assert.deepEqual(errors, []);
  console.log('Checkout browser PASS: quote, text-only non-approval, lost-response recovery, compact receipt, subsequent history/timeline on desktop and mobile, visible composer, reload, isolated sessions and discard.');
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
