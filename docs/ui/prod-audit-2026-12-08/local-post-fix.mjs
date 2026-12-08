const { chromium } = require('playwright');
const axeSource = require('axe-core').source;
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve('docs/ui/prod-audit-2026-12-08');
const BASE = process.argv[2] || 'http://127.0.0.1:8782/';
const WIDTHS = [{ width: 375, height: 812 }, { width: 1280, height: 900 }];
const THEMES = ['dark', 'light'];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const report = { generatedAt: new Date().toISOString(), base: BASE, runs: {} };
  for (const { width, height } of WIDTHS) {
    for (const theme of THEMES) {
      for (const auth of [false, true]) {
        const context = await browser.newContext({
          viewport: { width, height },
          colorScheme: theme,
          locale: 'pl-PL',
          serviceWorkers: 'block',
          reducedMotion: 'reduce',
        });
        await context.addInitScript(({ theme, auth }) => {
          localStorage.setItem('versus.theme', theme);
          if (auth) {
            localStorage.setItem('versus.token', 'test-token');
            localStorage.setItem('versus.device', 'dev-a11y');
          }
        }, { theme, auth });
        const page = await context.newPage();
        const errors = [];
        page.on('console', (msg) => {
          if (msg.type() === 'error') errors.push(msg.text());
        });
        page.on('pageerror', (err) => errors.push('PAGEERROR ' + err.message));
        await page.goto(BASE, { waitUntil: 'networkidle' });
        await page.waitForTimeout(700);
        await page.evaluate(axeSource);
        const violations = await page.evaluate(async () => {
          const result = await axe.run(document, {
            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
          });
          return result.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
        });
        const state = await page.evaluate(() => ({
          pairing: !document.querySelector('#pairing').hidden,
          app: !document.querySelector('#app').hidden,
          skipHidden: document.querySelector('#skip-link').hidden,
          skipVisible: document.querySelector('#skip-link').getBoundingClientRect().height > 0,
          active: document.activeElement.id || document.activeElement.tagName,
        }));
        report.runs[`${width}-${theme}-${auth ? 'app' : 'pairing'}`] = {
          violations,
          errors: [...new Set(errors)],
          state,
        };
        await context.close();
      }
    }
  }
  fs.writeFileSync(path.join(ROOT, 'local-post-fix.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
