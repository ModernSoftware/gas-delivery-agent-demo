import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const url = process.env.GAS_WEB_TEST_URL;
if (!url || new URL(url).hostname !== 'localhost') throw new Error('Local browser fixture required');
const chrome = process.env.CHROME_BIN || ['/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser',
  'C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find(existsSync);
if (!chrome) throw new Error('Set CHROME_BIN to Chrome/Chromium');
const browser = await chromium.launch({ executablePath:chrome, headless:true, timeout:45000 });
try {
  const contexts = await Promise.all([browser.newContext({viewport:{width:1280,height:900}}), browser.newContext({viewport:{width:390,height:844}})]);
  const pages = await Promise.all(contexts.map(c=>c.newPage()));
  const errors = [];
  for (const p of pages) { p.setDefaultTimeout(15000); p.on('pageerror', e=>errors.push(e.message)); }
  // A failed setup must reach the ordinary landing page, not a boundary error.
  await pages[0].goto(url);
  await pages[0].getByRole('link',{name:'Iniciar sesión',exact:true}).click();
  assert.equal(new URL(pages[0].url()).hostname, '127.0.0.1');
  await pages[0].getByRole('link',{name:'Sin vínculo',exact:true}).click();
  await pages[0].waitForURL(url+'/?login=failed');
  await pages[0].getByRole('link',{name:'Iniciar sesión',exact:true}).waitFor();
  assert.equal((await contexts[0].request.get(url+'/api/session')).status(),401);
  for (const [i,name] of ['Ana Demo','Comercio Demo'].entries()) {
    const page = pages[i];
    await page.goto(url);
    await page.getByRole('link',{name:'Iniciar sesión',exact:true}).waitFor();
    assert.equal((await contexts[i].request.get(url+'/api/session')).status(), 401);
    await page.getByRole('link',{name:'Iniciar sesión',exact:true}).click();
    assert.equal(new URL(page.url()).hostname, '127.0.0.1');
    await page.getByRole('link',{name,exact:true}).click();
    await page.waitForURL(url+'/');
    await page.getByText(`Sesión de ${name}`,{exact:true}).waitFor();
    await page.getByRole('button',{name:'Hablar con el asistente'}).click();
    const frame = page.frameLocator('#chat-frame');
    await frame.locator('#customer').filter({hasText:name}).waitFor();
    const data = await (await contexts[i].request.get(url+'/api/session')).json();
    assert.equal(data.customer.displayName,name);
    assert.equal(data.messages.length,0);
    assert.doesNotMatch(JSON.stringify(data), /access_token|refresh_token|id_token|Bearer /);
    assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0);
    assert.doesNotMatch(await page.evaluate(()=>document.cookie),/gas_login|gas_checkout_browser/);
    const cookies = await contexts[i].cookies();
    assert.equal(cookies.find(c=>c.name==='gas_login').httpOnly,true);
    if (process.env.GAS_WEB_SCREENSHOTS) {
      await mkdir(process.env.GAS_WEB_SCREENSHOTS,{recursive:true});
      await page.screenshot({path:join(process.env.GAS_WEB_SCREENSHOTS,`login-${i}.png`),fullPage:true});
    }
  }
  // Closing Ana's session clears her embedded widget and never changes Comercio's session.
  await pages[0].frameLocator('#chat-frame').getByRole('button',{name:'Cerrar sesión',exact:true}).click();
  await pages[0].getByRole('link',{name:'Iniciar sesión',exact:true}).waitFor();
  assert.equal((await contexts[0].request.get(url+'/api/session')).status(),401);
  assert.equal((await (await contexts[1].request.get(url+'/api/session')).json()).customer.displayName,'Comercio Demo');
  assert.deepEqual(errors,[]);
  console.log('Browser login: cross-site success/failure redirects, two users, desktop/mobile, embedded chat, HttpOnly cookies and logout passed.');
} finally { await browser.close(); }
