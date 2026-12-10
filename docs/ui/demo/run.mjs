/**
 * E2E statycznego demo Versus pod /demo/.
 *
 * Sprawdza: wejście bez tokenu, zero żądań do /v1/, przygotowane odpowiedzi,
 * samouczek 4/4, repozytorium demo, motyw, axe, CSP i 320 px bez przewijania.
 * Zwykły interfejs / nadal pokazuje parowanie.
 *
 * Uruchomienie: NODE_PATH=<node_modules> node docs/ui/demo/run.mjs
 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const axeSource = require('axe-core').source;

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const WEB = path.join(ROOT, 'server/app/web');
const OUT = path.dirname(fileURLToPath(import.meta.url));

const UI_CSP =
  "default-src 'self'; script-src 'self'; style-src 'self'; " +
  "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; " +
  "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";
const DEMO_CSP =
  "default-src 'self'; script-src 'self'; style-src 'self'; " +
  "img-src 'self' data:; connect-src 'none'; font-src 'self'; object-src 'none'; " +
  "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

const STATIC = new Map([
  ['/', ['index.html', 'text/html; charset=utf-8', UI_CSP]],
  ['/index.html', ['index.html', 'text/html; charset=utf-8', UI_CSP]],
  ['/app.js', ['app.js', 'text/javascript; charset=utf-8', UI_CSP]],
  ['/github-access.js', ['github-access.js', 'text/javascript; charset=utf-8', UI_CSP]],
  ['/demo/', ['demo/index.html', 'text/html; charset=utf-8', DEMO_CSP]],
  ['/demo/index.html', ['demo/index.html', 'text/html; charset=utf-8', DEMO_CSP]],
  ['/demo/demo.js', ['demo/demo.js', 'text/javascript; charset=utf-8', DEMO_CSP]],
  ['/demo/demo.css', ['demo/demo.css', 'text/css; charset=utf-8', DEMO_CSP]],
  ['/styles.css', ['styles.css', 'text/css; charset=utf-8', UI_CSP]],
  ['/tutorial/steps.js', ['tutorial/steps.js', 'text/javascript; charset=utf-8', UI_CSP]],
  ['/tutorial/tutorial.js', ['tutorial/tutorial.js', 'text/javascript; charset=utf-8', UI_CSP]],
  ['/tutorial/tutorial.css', ['tutorial/tutorial.css', 'text/css; charset=utf-8', UI_CSP]],
  ['/icon.svg', ['icon.svg', 'image/svg+xml', UI_CSP]],
]);

const requests = [];
const report = {
  generatedAt: new Date().toISOString(),
  checks: {},
  failures: [],
  requests: requests,
  axe: {},
  cspViolations: [],
  consoleErrors: [],
  screenshots: [],
  timingMs: null,
};

function check(name, condition, detail = '') {
  report.checks[name] = Boolean(condition);
  if (!condition) report.failures.push(detail ? `${name}: ${detail}` : name);
  return condition;
}

function securityHeaders(csp) {
  return {
    'Content-Security-Policy': csp,
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'no-referrer',
    'Cache-Control': 'no-store',
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Resource-Policy': 'same-origin',
  };
}

function sendStatic(res, entry) {
  const [name, type, csp] = entry;
  const body = fs.readFileSync(path.join(WEB, name));
  res.writeHead(200, {
    ...securityHeaders(csp),
    'Content-Type': type,
    'Content-Length': body.length,
  });
  res.end(body);
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url || '/', 'http://127.0.0.1');
  requests.push(url.pathname);

  if (url.pathname === '/axe.min.js') {
    const body = Buffer.from(axeSource, 'utf-8');
    res.writeHead(200, {
      ...securityHeaders(DEMO_CSP),
      'Content-Type': 'text/javascript; charset=utf-8',
      'Content-Length': body.length,
    });
    return res.end(body);
  }
  if (url.pathname === '/ready') {
    const body = Buffer.from(JSON.stringify({ status: 'ok' }), 'utf-8');
    res.writeHead(200, {
      ...securityHeaders(UI_CSP),
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Length': body.length,
    });
    return res.end(body);
  }
  const entry = STATIC.get(url.pathname);
  if (!entry) {
    res.writeHead(404, { ...securityHeaders(UI_CSP), 'Content-Type': 'text/plain; charset=utf-8' });
    return res.end('not found');
  }
  return sendStatic(res, entry);
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}/`;

const { TUTORIAL_STEPS } = await import(
  pathToFileURL(path.join(WEB, 'tutorial/steps.js')).href
);

const screenshots = [];

async function addObservers(context) {
  await context.addInitScript(() => {
    window.__csp = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__csp.push({
        directive: event.violatedDirective,
        blocked: event.blockedURI,
      });
    });
  });
}

async function newPage(browser, { width = 1280, height = 900, theme = 'dark' } = {}) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    reducedMotion: 'reduce',
    serviceWorkers: 'block',
  });
  await addObservers(context);
  const page = await context.newPage();
  const errors = [];
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('pageerror', (error) => errors.push(`PAGE ${error.message}`));
  return { context, page, errors };
}

async function shot(page, name) {
  const file = path.join(OUT, name);
  await page.screenshot({ path: file, type: 'jpeg', quality: 82 });
  screenshots.push(file);
  return file;
}

async function runAxe(page, name) {
  await page.addScriptTag({ url: `${base}axe.min.js` });
  const result = await page.evaluate(async () => {
    if (typeof axe === 'undefined') return { error: 'axe nie załadował się' };
    const run = await axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    });
    return run.violations.map((violation) => ({
      id: violation.id,
      impact: violation.impact,
      nodes: violation.nodes.length,
    }));
  });
  report.axe[name] = result;
  check(`axe-${name}`, Array.isArray(result) && result.length === 0, JSON.stringify(result));
}

async function stepState(page, id) {
  return page.evaluate((stepId) => {
    const item = document.querySelector(`.tutorial-step[data-step-id="${stepId}"]`);
    return {
      done: item?.classList.contains('is-done') || false,
      state: item?.querySelector('.tutorial-step-state')?.textContent || '',
    };
  }, id);
}

async function countText(page) {
  return page.textContent('#tutorial-count');
}

async function horizontalOverflow(page) {
  return page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    bodyWidth: document.body.scrollWidth,
  }));
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  try {
    const started = Date.now();

    /* ---------- zwykły /versus/ nadal wymaga parowania ---------- */
    {
      const { context, page, errors } = await newPage(browser);
      await page.goto(base, { waitUntil: 'domcontentloaded' });
      await page.waitForSelector('#pairing:not([hidden])', { timeout: 10000 });
      check('pairing-visible-without-token', await page.locator('#pairing').isVisible());
      check('app-hidden-without-token', await page.locator('#app').isHidden());
      check('pairing-form-label', (await page.textContent('#pairing h1'))?.includes('Połącz'));
      check('pairing-has-no-demo-banner', (await page.locator('.demo-banner').count()) === 0);
      check(
        'pairing-does-not-load-demo',
        await page.evaluate(() => ![...document.scripts].some((script) => script.src.includes('/demo/'))),
      );
      report.consoleErrors.push(...errors);
      await shot(page, 'demo-pairing-1280.jpg');
      await context.close();
    }

    /* ---------- demo bez tokenu: 4 kroki prawdziwymi akcjami ---------- */
    const { context, page, errors } = await newPage(browser);
    await page.goto(`${base}demo/`, { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });

    check('demo-visible-without-token', await page.locator('#app').isVisible());
    check('demo-no-pairing-screen', (await page.locator('#pairing').count()) === 0);
    check(
      'demo-banner',
      (await page.textContent('.demo-banner'))?.includes('Demo - odpowiedzi przygotowane'),
    );
    check('demo-title', (await page.title()).includes('demo'));
    check('demo-model-options', (await page.locator('#model-select option').count()) >= 4);
    check('demo-history-items', (await page.locator('.conv').count()) === 3);
    check(
      'demo-no-horizontal-scroll-1280',
      await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1),
    );

    await page.click('#open-tutorial');
    await page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    await page.waitForSelector('.tutorial-step', { timeout: 10000 });

    const first = await page.evaluate((steps) => ({
      count: document.querySelector('#tutorial-count')?.textContent,
      items: [...document.querySelectorAll('.tutorial-step')].map((item) => item.dataset.stepId),
      firstWhy: document.querySelector('.tutorial-step[data-step-id="ask-first"] .tutorial-step-why')?.textContent,
      anchors: steps.map((step) => ({
        id: step.id,
        found: Boolean(document.querySelector(`[data-tour="${step.anchor}"]`)),
      })),
    }), TUTORIAL_STEPS);

    check('tutorial-count-4', first.count === '0 z 4');
    check('tutorial-items-4', first.items.length === 4, JSON.stringify(first.items));
    check(
      'tutorial-demo-warning',
      /demo statyczne/i.test(first.firstWhy || '') && !/NVIDIA/.test(first.firstWhy || ''),
      first.firstWhy,
    );
    check('tutorial-anchors', first.anchors.every((anchor) => anchor.found), JSON.stringify(first.anchors));
    await shot(page, 'demo-tutorial-1280.jpg');

    await page.fill('#input', 'Wyjaśnij w pięciu punktach, czym jest edge computing.');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 20000 });
    await page.waitForTimeout(100);
    check('answer-is-scripted', (await page.textContent('.msg.assistant .msg-text'))?.includes('Odpowiedź przygotowana'));
    check('ask-first-done', (await stepState(page, 'ask-first')).done);
    check('count-after-ask', (await countText(page)) === '1 z 4');

    await page.selectOption('#model-select', 'ultra');
    await page.waitForTimeout(100);
    check('answer-source-done', (await stepState(page, 'answer-source')).done);
    check('count-after-model', (await countText(page)) === '2 z 4');
    check(
      'model-label-visible',
      (await page.textContent('.msg.assistant .msg-model'))?.includes('Ultra 550B'),
    );

    await page.click('#open-github');
    await page.waitForFunction(() => document.querySelectorAll('.github-entry').length >= 2, { timeout: 10000 });
    check('repo-demo-entries', (await page.locator('.github-entry').count()) >= 2);
    check('open-repo-done', (await stepState(page, 'open-repo')).done);
    check('count-after-repo', (await countText(page)) === '3 z 4');
    check(
      'repo-note-says-demo',
      (await page.textContent('#github-note'))?.includes('demonstracyjne'),
    );
    await page.locator('.github-entry[data-type="file"]').first().click();
    await page.waitForSelector('#github-preview:not([hidden])', { timeout: 5000 });
    check(
      'repo-preview-demo-file',
      (await page.textContent('#github-preview-text'))?.includes('przykładowe repozytorium'),
    );
    await page.keyboard.press('Escape');

    await page.click('#open-settings');
    await page.waitForSelector('#settings[open]', { timeout: 5000 });
    await page.selectOption('#setting-theme', 'light');
    await page.click('#save-settings');
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'light', { timeout: 10000 });
    await page.waitForTimeout(150);
    check('change-theme-done', (await stepState(page, 'change-theme')).done);
    check('count-4', (await countText(page)) === '4 z 4');
    check(
      'tutorial-complete',
      (await page.locator('#tutorial-complete').isVisible()) &&
        (await page.locator('#tutorial-close').isVisible()),
    );
    await shot(page, 'demo-complete-1280.jpg');

    const stored = await page.evaluate(() => localStorage.getItem('versus.tutorial.v1'));
    const storedData = JSON.parse(stored || '{}');
    check(
      'tutorial-storage',
      JSON.stringify(storedData) === JSON.stringify({
        done: ['ask-first', 'answer-source', 'open-repo', 'change-theme'],
        dismissed: false,
      }),
      stored,
    );
    check(
      'theme-storage',
      await page.evaluate(() => localStorage.getItem('versus.demo.theme') === 'light'),
    );

    const cspViolations = await page.evaluate(() => window.__csp || []);
    report.cspViolations.push(...cspViolations);
    check('csp-no-violations', cspViolations.length === 0, JSON.stringify(cspViolations));
    report.consoleErrors.push(...errors);
    check('console-no-errors', errors.length === 0, JSON.stringify(errors));

    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
    await page.click('#open-tutorial');
    await page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    check(
      'tutorial-persists-reload',
      (await page.textContent('#tutorial-badge')) === '4/4',
    );
    check(
      'theme-persists-reload',
      (await page.evaluate(() => document.documentElement.dataset.theme)) === 'light',
    );

    // Historia: kliknięcie wczytuje przygotowaną rozmowę.
    await page.click('.conv >> nth=1');
    await page.waitForSelector('.msg.assistant', { timeout: 5000 });
    check('history-loads-thread', (await page.locator('.msg.user').count()) === 1);
    check(
      'history-title',
      (await page.textContent('#chat-title'))?.includes('Testy funkcji'),
    );

    await runAxe(page, 'demo-desktop');

    /* ---------- 320 px bez poziomego przewijania ---------- */
    const narrow = await newPage(browser, { width: 320, height: 720 });
    await narrow.page.goto(`${base}demo/`, { waitUntil: 'domcontentloaded' });
    await narrow.page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
    const overflow = await horizontalOverflow(narrow.page);
    check(
      'no-horizontal-scroll-320',
      overflow.scrollWidth <= overflow.clientWidth + 1,
      JSON.stringify(overflow),
    );
    check(
      'banner-visible-320',
      await narrow.page.locator('.demo-banner').isVisible(),
    );
    await narrow.page.click('#open-tutorial');
    await narrow.page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    await narrow.page.waitForSelector('.tutorial-step', { timeout: 10000 });
    check(
      'tutorial-narrow-one-step',
      (await narrow.page.locator('.tutorial-step').count()) === 1,
    );
    check(
      'tutorial-expand-visible-320',
      await narrow.page.locator('#tutorial-expand').isVisible(),
    );
    await narrow.page.click('#tutorial-expand');
    await narrow.page.waitForTimeout(100);
    check(
      'tutorial-expanded-4-steps-320',
      (await narrow.page.locator('.tutorial-step').count()) === 4,
    );
    const overflowExpanded = await horizontalOverflow(narrow.page);
    check(
      'no-horizontal-scroll-320-expanded',
      overflowExpanded.scrollWidth <= overflowExpanded.clientWidth + 1,
      JSON.stringify(overflowExpanded),
    );
    await shot(narrow.page, 'demo-320-expanded.jpg');
    await runAxe(narrow.page, 'demo-320');
    await narrow.page.goto(`${base}demo/?samouczek=1`, { waitUntil: 'domcontentloaded' });
    await narrow.page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    check('tutorial-force-open-param', await narrow.page.locator('#tutorial').isVisible());
    report.cspViolations.push(...(await narrow.page.evaluate(() => window.__csp || [])));
    report.consoleErrors.push(...narrow.errors);
    check('console-no-errors-320', narrow.errors.length === 0, JSON.stringify(narrow.errors));
    await narrow.context.close();

    await context.close();

    const banned = requests.filter(
      (item) =>
        item.startsWith('/v1/') ||
        item === '/ready' ||
        item === '/health' ||
        item.startsWith('/v1'),
    );
    check('zero-api-requests', banned.length === 0, JSON.stringify(banned));
    check(
      'only-demo-and-static-requests',
      requests.every((item) =>
        item === '/' ||
        item === '/ready' ||
        item === '/index.html' ||
        item.startsWith('/demo/') ||
        item.startsWith('/tutorial/') ||
        item === '/styles.css' ||
        item === '/icon.svg' ||
        item === '/axe.min.js' ||
        item === '/app.js' ||
        item === '/github-access.js',
      ),
      JSON.stringify(requests),
    );
    check(
      'demo-csp-header-connect-none',
      DEMO_CSP.includes("connect-src 'none'") && !DEMO_CSP.includes("'unsafe-inline'"),
    );
    report.timingMs = Date.now() - started;

    const payload = {
      ...report,
      screenshots: screenshots.map((file) => path.basename(file)),
      base,
      steps: TUTORIAL_STEPS.map((step) => step.id),
    };
    fs.writeFileSync(path.join(OUT, 'demo-report.json'), JSON.stringify(payload, null, 2));
    if (report.failures.length) {
      console.error('FAIL', report.failures);
      process.exitCode = 1;
    } else {
      console.log(`OK demo: ${Object.keys(report.checks).length} checks, ${report.timingMs} ms`);
    }
  } finally {
    await browser.close();
    server.close();
  }
})();
