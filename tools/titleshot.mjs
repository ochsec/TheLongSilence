import { chromium } from 'playwright';
const browser = await chromium.launch({ headless: true, args: ['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist','--hide-scrollbars'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
await page.goto((process.env.GAME_URL || (process.env.GAME_URL || 'http://localhost:5173')) + '/', { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => { const b = document.getElementById('bootStart'); return b && !b.hidden; }, { timeout: 120000 });
await page.waitForTimeout(1500);
await page.screenshot({ path: process.argv[2] });
await browser.close();
