/* Zrzuty stanów UI do porównania przed/po. */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const args = Object.fromEntries(
  process.argv.slice(2).map((arg) => {
    const [key, value] = arg.replace(/^--/, '').split('=');
    return [key, value ?? 'true'];
  }),
);
const BASE = args.base || 'http://127.0.0.1:8795';
const LABEL = args.label || 'before';
const OUT = path.resolve(args.out || path.join(__dirname, 'screens', LABEL));
const VIEWPORTS = [
  { name: '320', width: 320, height: 800 },
  { name: '1280', width: 1280, height: 900 },
];

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  for (const viewport of VIEWPORTS) {
    for (const state of ['pairing', 'empty', 'long-top', 'long-bottom', 'repo']) {
      const context = await browser.newContext({
        viewport: { width: viewport.width, height: viewport.height },
        colorScheme: 'dark',
        reducedMotion: 'reduce',
        serviceWorkers: 'block',
      });
      const page = await context.newPage();
      const perf = state.startsWith('long') ? 'long' : state;
      await page.goto(`${BASE}/?perf=${perf}`, { waitUntil: 'domcontentloaded' });
      if (state === 'pairing') {
        await page.waitForSelector('#pairing:not([hidden])', { timeout: 10000 });
      } else {
        await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
      }
      if (state.startsWith('long')) {
        await page.waitForFunction(() => document.querySelectorAll('.msg').length >= 200, { timeout: 30000 });
        if (state === 'long-bottom') {
          await page.evaluate(async () => {
            const el = document.querySelector('.messages');
            const frame = () => new Promise((resolve) => requestAnimationFrame(resolve));
            el.style.scrollBehavior = 'auto';
            const target = () => {
              el.scrollTop = el.scrollHeight;
            };
            target();
            await frame();
            target();
            await new Promise((resolve) => setTimeout(resolve, 150));
            target();
          });
        }
      }
      if (state === 'repo') {
        await page.waitForFunction(() => document.querySelectorAll('.github-entry').length >= 40, { timeout: 20000 });
      }
      await page.waitForTimeout(500);
      const file = path.join(OUT, `${viewport.name}-${state}.jpg`);
      await page.screenshot({ path: file, type: 'jpeg', quality: 90 });
      console.log(file);
      await context.close();
    }
  }
  await browser.close();
})();
