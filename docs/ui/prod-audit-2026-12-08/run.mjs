const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const axeSource = require('axe-core').source;

const ROOT = path.resolve('docs/ui/prod-audit-2026-12-08');
const BASE = process.argv[2] || 'https://dremauslab.pl/versus/';
const WIDTHS = [
  { width: 375, height: 812 },
  { width: 1280, height: 900 },
];
const THEMES = ['dark', 'light'];

async function newPage(browser, width, height, theme) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    locale: 'pl-PL',
    serviceWorkers: 'allow',
    reducedMotion: 'reduce',
  });
  await context.addInitScript(({ theme }) => {
    localStorage.setItem('versus.theme', theme);
    window.__csp = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__csp.push({
        directive: event.violatedDirective,
        blocked: event.blockedURI,
        sample: event.sample,
      });
    });
  }, { theme });
  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  const failed = [];
  const bad = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error' || msg.type() === 'warning') {
      consoleErrors.push(`${msg.type()}: ${msg.text()}`);
    }
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  page.on('requestfailed', (req) => {
    failed.push(`${req.method()} ${req.url()} :: ${req.failure()?.errorText}`);
  });
  page.on('response', (res) => {
    if (res.status() >= 400) bad.push(`${res.status()} ${res.url()}`);
  });
  await page.goto(BASE, { waitUntil: 'networkidle', timeout: 45000 });
  await page.waitForTimeout(600);
  return { context, page, consoleErrors, pageErrors, failed, bad };
}

async function shot(page, width, theme, state) {
  const target = path.join(ROOT, `${width}-${theme}-${state}.jpg`);
  await page.screenshot({ path: target, type: 'jpeg', quality: 84, fullPage: false });
  return target;
}

async function runAxe(page) {
  await page.evaluate(axeSource);
  return page.evaluate(async () => {
    const result = await axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    });
    return result.violations.map((v) => ({
      id: v.id,
      impact: v.impact,
      help: v.help,
      nodes: v.nodes.map((n) => ({ target: n.target, summary: n.failureSummary })),
    }));
  });
}

async function inspect(page) {
  return page.evaluate(() => {
    const visible = (el) => {
      if (!el) return false;
      const style = getComputedStyle(el);
      const rect = el.getBoundingClientRect();
      return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
    };
    const targets = [...document.querySelectorAll('button, a[href], summary, input:not([type="hidden"])')]
      .filter(visible)
      .map((el) => {
        const rect = el.getBoundingClientRect();
        return {
          tag: el.tagName.toLowerCase(),
          text: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 48),
          w: Math.round(rect.width),
          h: Math.round(rect.height),
        };
      });
    const skip = document.querySelector('a.skip');
    const skipTarget = skip ? document.querySelector(skip.getAttribute('href')) : null;
    return {
      title: document.title,
      lang: document.documentElement.lang,
      themeColor: document.querySelector('meta[name="theme-color"]')?.content,
      pairingVisible: visible(document.querySelector('#pairing')),
      appHidden: document.querySelector('#app')?.hidden,
      githubButtonHidden: document.querySelector('#open-github')?.hidden,
      skipVisible: visible(skip),
      skipHref: skip?.getAttribute('href'),
      skipTargetVisible: visible(skipTarget),
      heading: document.querySelector('h1')?.textContent?.trim(),
      overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      smallTargets: targets.filter((t) => t.w < 44 || t.h < 44),
      cspViolations: window.__csp || [],
      pairingText: document.querySelector('#pairing')?.innerText?.replace(/\s+/g, ' ').trim().slice(0, 400),
    };
  });
}

async function main() {
  fs.mkdirSync(ROOT, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const report = { url: BASE, generatedAt: new Date().toISOString(), screenshots: [], runs: {} };

  for (const { width, height } of WIDTHS) {
    for (const theme of THEMES) {
      const { context, page, consoleErrors, pageErrors, failed, bad } = await newPage(browser, width, height, theme);
      const key = `${width}-${theme}`;
      report.screenshots.push(await shot(page, width, theme, 'pairing'));
      const base = await inspect(page);
      const axe = await runAxe(page);

      await page.locator('details.token-fallback summary').click();
      await page.waitForTimeout(200);
      report.screenshots.push(await shot(page, width, theme, 'token'));
      const withToken = await inspect(page);
      const axeToken = await runAxe(page);

      report.runs[key] = {
        axe,
        axeToken,
        inspect: base,
        inspectToken: withToken,
        consoleErrors: [...new Set(consoleErrors)],
        pageErrors: [...new Set(pageErrors)],
        failedRequests: [...new Set(failed)],
        badResponses: [...new Set(bad)],
      };
      await context.close();
    }
  }

  fs.writeFileSync(path.join(ROOT, 'prod-audit.json'), JSON.stringify(report, null, 2));
  const summary = Object.fromEntries(
    Object.entries(report.runs).map(([k, v]) => [k, {
      axe: v.axe.length,
      axeToken: v.axeToken.length,
      console: v.consoleErrors.length,
      pageErrors: v.pageErrors.length,
      failed: v.failedRequests.length,
      bad: v.badResponses.length,
      overflow: v.inspect.overflow,
      small: v.inspect.smallTargets.length,
      skipVisible: v.inspect.skipVisible,
      skipTargetVisible: v.inspect.skipTargetVisible,
      githubHidden: v.inspect.githubButtonHidden,
      pairing: v.inspect.pairingVisible,
      appHidden: v.inspect.appHidden,
    }]),
  );
  console.log(JSON.stringify(summary, null, 2));
  for (const [k, v] of Object.entries(report.runs)) {
    if (v.axe.length) console.log(k, 'AXE', JSON.stringify(v.axe));
    if (v.consoleErrors.length) console.log(k, 'CONSOLE', JSON.stringify(v.consoleErrors));
    if (v.badResponses.length) console.log(k, 'BAD', JSON.stringify(v.badResponses));
    if (v.inspect.cspViolations.length) console.log(k, 'CSP', JSON.stringify(v.inspect.cspViolations));
  }
  await browser.close();
}

main().catch((error) => { console.error(error); process.exit(1); });
