// Does a build boot? node tools/bootcheck.mjs http://localhost:5174/?record=30
import { chromium } from 'playwright';
const url = process.argv[2];
const browser = await chromium.launch({ headless: true, args: ['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist','--hide-scrollbars'] });
const page = await browser.newPage({ viewport: { width: 800, height: 450 } });
page.on('pageerror', (e) => console.log('[pageerror]', e.message.slice(0, 200)));
page.on('console', (m) => { if (m.type() === 'error') console.log('[err]', m.text().slice(0, 200)); });
const t0 = Date.now();
await page.goto(url, { waitUntil: 'domcontentloaded' });
try {
  await page.waitForFunction(() => { const b = document.getElementById('bootStart'); return b && !b.hidden; }, null, { timeout: 150000 });
  console.log('booted in', ((Date.now() - t0) / 1000).toFixed(1), 's; status:', await page.evaluate(() => document.getElementById('bootStatus')?.textContent));
} catch (e) { console.log('NOT BOOTED after 150 s; status:', await page.evaluate(() => document.getElementById('bootStatus')?.textContent)); }
await browser.close();
