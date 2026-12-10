/**
 * E2E samouczka Versus: kotwice, ścieżka zadań, localStorage, klawiatura,
 * axe i 0 naruszeń CSP (nagłówki jak z produkcji).
 *
 * Uruchomienie: NODE_PATH=<node_modules> node docs/ui/tutorial/run.mjs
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
const TOKEN = 'test-token';
const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self'; " +
  "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; " +
  "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

const META = {
  provider: 'mock',
  models: {
    auto: 'auto',
    router: 'mock/router',
    main: 'mock/main',
    alt: 'mock/alt',
    vision: 'mock/vision',
    code: 'mock/code',
  },
  thinking_models: [],
  code_model_enabled: true,
};
let SETTINGS = { language: 'pl', thinking: 'off', chat_model: 'qwen' };
const READY = {
  status: 'ok',
  provider: 'mock',
  configured: true,
  models: {
    router: META.models.router,
    main: META.models.main,
    alt: META.models.alt,
    vision: META.models.vision,
    code: META.models.code,
  },
};
const CONVERSATIONS = {
  data: [{ id: 'c1', title: 'Samouczek: pierwsza rozmowa', created: 1765000000 }],
};
const REPOS = [
  { full_name: 'Dremaus/Versus', private: true },
  { full_name: 'Dremaus/epapug', private: true },
];
const TREE = [
  { name: 'README.md', type: 'file', size: 1200, path: 'README.md' },
  { name: 'server', type: 'dir', size: 0, path: 'server' },
];
const FILE_TEXT = '# Versus\n\nPlik testowy samouczka.\n';
const ANSWER =
  'To jest odpowiedź testowa. Samouczek odhacza się po prawdziwej akcji. ' +
  'Możesz zmienić model, otworzyć repozytorium i wybrać motyw.';

const STATIC = new Map([
  ['/', ['index.html', 'text/html; charset=utf-8']],
  ['/index.html', ['index.html', 'text/html; charset=utf-8']],
  ['/app.js', ['app.js', 'text/javascript; charset=utf-8']],
  ['/github-access.js', ['github-access.js', 'text/javascript; charset=utf-8']],
  ['/tutorial/steps.js', ['tutorial/steps.js', 'text/javascript; charset=utf-8']],
  ['/tutorial/tutorial.js', ['tutorial/tutorial.js', 'text/javascript; charset=utf-8']],
  ['/tutorial/tutorial.css', ['tutorial/tutorial.css', 'text/css; charset=utf-8']],
  ['/styles.css', ['styles.css', 'text/css; charset=utf-8']],
  ['/manifest.webmanifest', ['manifest.webmanifest', 'application/manifest+json; charset=utf-8']],
  ['/icon.svg', ['icon.svg', 'image/svg+xml']],
  ['/icon-192.png', ['icon-192.png', 'image/png']],
  ['/icon-512.png', ['icon-512.png', 'image/png']],
  ['/sw.js', ['sw.js', 'text/javascript; charset=utf-8']],
]);

const SECURITY = {
  'Content-Security-Policy': CSP,
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'Cache-Control': 'no-store',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
};

function sendJson(res, payload, status = 200) {
  const body = Buffer.from(JSON.stringify(payload), 'utf-8');
  res.writeHead(status, {
    ...SECURITY,
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': body.length,
  });
  res.end(body);
}

function sendStatic(res, name, type) {
  const body = fs.readFileSync(path.join(WEB, name));
  res.writeHead(200, { ...SECURITY, 'Content-Type': type, 'Content-Length': body.length });
  res.end(body);
}

function sendAxe(res, source) {
  const body = Buffer.from(source, 'utf-8');
  res.writeHead(200, {
    ...SECURITY,
    'Content-Type': 'text/javascript; charset=utf-8',
    'Content-Length': body.length,
  });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    let raw = '';
    req.on('data', (chunk) => {
      raw += chunk;
    });
    req.on('end', () => resolve(raw));
  });
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function chat(req, res) {
  const raw = await readBody(req);
  let prompt = '';
  try {
    const data = JSON.parse(raw || '{}');
    prompt = String(data.messages?.at(-1)?.content || '');
  } catch {
    prompt = '';
  }
  res.writeHead(200, {
    ...SECURITY,
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache, no-transform',
    'X-Accel-Buffering': 'no',
    'X-Versus-Model': META.models.main,
    'X-Versus-Route': 'chat',
    'X-Versus-Conversation': 'c1',
  });
  const pieces = ANSWER.match(/.{1,24}/gs) || [ANSWER];
  for (let index = 0; index < pieces.length; index += 1) {
    res.write(
      `data: ${JSON.stringify({ choices: [{ delta: { content: pieces[index] } }] })}\n\n`,
    );
    await sleep(8);
  }
  res.write(
    `data: ${JSON.stringify({ usage: { prompt_tokens: 12, completion_tokens: pieces.length, total_tokens: 12 + pieces.length } })}\n\n`,
  );
  res.write('data: [DONE]\n\n');
  res.end();
  return prompt;
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url || '/', 'http://127.0.0.1');
  const method = req.method || 'GET';

  if (url.pathname === '/ready') return sendJson(res, READY);
  if (url.pathname === '/axe.min.js') return sendAxe(res, axeSource);
  if (url.pathname.startsWith('/v1/')) {
    if (req.headers.authorization !== `Bearer ${TOKEN}`) {
      return sendJson(res, { detail: 'Brak dostępu' }, 401);
    }
    if (method === 'GET' && url.pathname === '/v1/meta') return sendJson(res, META);
    if (method === 'GET' && url.pathname === '/v1/settings') return sendJson(res, SETTINGS);
    if (method === 'PATCH' && url.pathname === '/v1/settings') {
      try {
        const body = JSON.parse((await readBody(req)) || '{}');
        SETTINGS = { ...SETTINGS, ...body };
      } catch {
        return sendJson(res, { detail: 'Nieprawidłowy JSON' }, 400);
      }
      return sendJson(res, SETTINGS);
    }
    if (method === 'GET' && url.pathname === '/v1/models') {
      return sendJson(res, { object: 'list', data: [{ id: 'auto', object: 'model' }] });
    }
    if (method === 'GET' && url.pathname === '/v1/conversations') {
      return sendJson(res, CONVERSATIONS);
    }
    if (method === 'GET' && url.pathname === '/v1/conversations/c1') {
      return sendJson(res, { id: 'c1', title: CONVERSATIONS.data[0].title, messages: [] });
    }
    if (method === 'GET' && url.pathname === '/v1/github/status') {
      return sendJson(res, { allowed: true, authenticated: true, user: 'owner', mode: 'token' });
    }
    if (method === 'GET' && url.pathname === '/v1/github/repos') {
      return sendJson(res, { data: REPOS });
    }
    if (method === 'GET' && url.pathname.startsWith('/v1/github/repos/') && url.pathname.endsWith('/tree')) {
      return sendJson(res, { owner: 'Dremaus', repo: 'Versus', path: '', ref: '', entries: TREE });
    }
    if (method === 'GET' && url.pathname.startsWith('/v1/github/repos/') && url.pathname.endsWith('/file')) {
      return sendJson(res, {
        owner: 'Dremaus',
        repo: 'Versus',
        ref: '',
        name: 'README.md',
        path: 'README.md',
        text: FILE_TEXT,
      });
    }
    if (method === 'DELETE' && url.pathname === '/v1/devices/me') {
      return sendJson(res, { revoked: 'dev-tutorial' });
    }
    if (method === 'POST' && url.pathname === '/v1/chat/completions') {
      await chat(req, res);
      return;
    }
    return sendJson(res, { detail: 'Not Found' }, 404);
  }

  const entry = STATIC.get(url.pathname);
  if (!entry) {
    res.writeHead(404, { ...SECURITY, 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('not found');
    return;
  }
  sendStatic(res, entry[0], entry[1]);
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}/`;
const { TUTORIAL_STEPS } = await import(
  pathToFileURL(path.join(WEB, 'tutorial/steps.js')).href
);

const report = {
  generatedAt: new Date().toISOString(),
  base,
  steps: TUTORIAL_STEPS,
  checks: {},
  failures: [],
  timingMs: null,
  anchors: [],
  axe: {},
  cspViolations: [],
  consoleErrors: [],
  screenshots: [],
};
const screenshots = [];

function check(name, condition, detail = '') {
  report.checks[name] = Boolean(condition);
  if (!condition) {
    report.failures.push(detail ? `${name}: ${detail}` : name);
  }
  return condition;
}

async function addObservers(context) {
  await context.addInitScript(() => {
    window.__csp = JSON.parse(sessionStorage.getItem('__versus_csp') || '[]');
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__csp.push({
        directive: event.violatedDirective,
        blocked: event.blockedURI,
      });
      sessionStorage.setItem('__versus_csp', JSON.stringify(window.__csp));
    });
    window.__cls = 0;
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.__cls += entry.value;
        }
      }).observe({ type: 'layout-shift', buffered: true });
    } catch {}
  });
}

async function newPage(browser, { width = 1280, height = 900, theme = 'dark' } = {}) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    reducedMotion: 'reduce',
    serviceWorkers: 'block',
  });
  await context.addInitScript(({ theme }) => {
    localStorage.setItem('versus.token', 'test-token');
    localStorage.setItem('versus.device', 'dev-tutorial');
    localStorage.setItem('versus.theme', theme);
    sessionStorage.removeItem('__versus_csp');
  }, { theme });
  await addObservers(context);
  const page = await context.newPage();
  const errors = [];
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('pageerror', (error) => errors.push(`PAGE ${error.message}`));
  return { context, page, errors };
}

async function waitApp(page) {
  await page.waitForSelector('#app:not([hidden])', { timeout: 15000 });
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

async function openFirstVisit(browser, options = {}) {
  const { context, page, errors } = await newPage(browser, options);
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  await waitApp(page);
  if (await page.locator('#tutorial').isHidden()) {
    await page.click('#open-tutorial');
  }
  await page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
  await page.waitForSelector('.tutorial-step', { timeout: 10000 });
  report.consoleErrors.push(...errors);
  return { context, page, errors };
}

function stepState(page, id) {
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

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  try {
    const started = Date.now();
    const { context, page, errors } = await openFirstVisit(browser);
    const first = await page.evaluate((steps) => ({
      count: document.querySelector('#tutorial-count')?.textContent,
      expanded: document.querySelector('#open-tutorial')?.getAttribute('aria-expanded'),
      panelLabelled: document.querySelector('#tutorial')?.getAttribute('aria-labelledby'),
      items: [...document.querySelectorAll('.tutorial-step')].map((item) => item.dataset.stepId),
      anchors: steps.map((step) => ({
        id: step.id,
        found: Boolean(document.querySelector(`[data-tour="${step.anchor}"]`)),
      })),
      uniqueAnchors:
        new Set([...document.querySelectorAll('[data-tour]')].map((el) => el.dataset.tour)).size,
    }), TUTORIAL_STEPS);

    check('panel-open-from-button', first.count === '0 z 4' && first.expanded === 'true');
    check('panel-count-4', first.items.length === 4);
    check('panel-labelled', first.panelLabelled === 'tutorial-title');
    check('anchors-present', first.anchors.every((anchor) => anchor.found), JSON.stringify(first.anchors));
    check('anchors-unique', first.uniqueAnchors === TUTORIAL_STEPS.length);
    check(
      'step-text-limits',
      TUTORIAL_STEPS.every((step) => step.title.length <= 40 && step.why.length <= 120),
    );
    check(
      'nvidia-warning-before-first-question',
      /NVIDIA/.test(TUTORIAL_STEPS[0].why) && (await stepState(page, 'ask-first')).state === 'Do zrobienia:',
    );
    report.anchors = first.anchors;

    await shot(page, 'panel-dark-1280.jpg');

    // Pokaż mi + Escape: fokus na kotwicy, potem powrót do przycisku.
    const showFirst = page.locator('.tutorial-show[data-tour-show="ask-first"]');
    await showFirst.focus();
    await page.keyboard.press('Enter');
    await page.waitForTimeout(150);
    check(
      'show-me-focus',
      (await page.evaluate(() => document.activeElement?.id)) === 'input' &&
        (await page.locator('.tour-highlight').count()) === 1,
    );
    await shot(page, 'highlight-dark-1280.jpg');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(100);
    check(
      'escape-returns-focus',
      (await page.evaluate(() => document.activeElement?.dataset?.tourShow)) === 'ask-first' &&
        (await page.locator('.tour-highlight').count()) === 0,
    );

    // Krok 1: pierwsze pytanie.
    await page.fill('#input', 'Pierwsze pytanie w samouczku');
    await page.keyboard.press('Enter');
    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 20000 });
    await page.waitForTimeout(100);
    check('step-ask-done', (await stepState(page, 'ask-first')).done);
    check('live-announcement', (await page.textContent('#tutorial-status')).includes('Zrobione:'));
    check('count-1', (await countText(page)) === '1 z 4');

    // Krok 2: model po odpowiedzi.
    const values = await page.locator('#model-select option').evaluateAll((options) => options.map((option) => option.value));
    const target = values.find((value) => value && value !== 'auto');
    await page.selectOption('#model-select', target);
    await page.waitForTimeout(100);
    check('step-model-done', (await stepState(page, 'answer-source')).done);
    check('count-2', (await countText(page)) === '2 z 4');

    // Krok 3: repozytorium.
    await page.click('#open-github');
    await page.waitForFunction(() => document.querySelectorAll('.github-entry').length >= 2, { timeout: 15000 });
    check('step-repo-done', (await stepState(page, 'open-repo')).done);
    check('count-3', (await countText(page)) === '3 z 4');
    await page.keyboard.press('Escape');

    // Krok 4: motyw.
    await page.click('#open-settings');
    await page.selectOption('#setting-theme', 'light');
    await page.click('#save-settings');
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'light', { timeout: 10000 });
    await page.waitForTimeout(150);
    check('step-theme-done', (await stepState(page, 'change-theme')).done);
    check('count-4', (await countText(page)) === '4 z 4');
    check(
      'complete-message',
      (await page.locator('#tutorial-complete').isVisible()) &&
        (await page.locator('#tutorial-close').isVisible()),
    );
    report.timingMs = Date.now() - started;
    await shot(page, 'complete-dark-1280.jpg');

    const stored = await page.evaluate(() => localStorage.getItem('versus.tutorial.v1'));
    const storedData = JSON.parse(stored || '{}');
    check('stored-only-ids', JSON.stringify(storedData) === JSON.stringify({
      done: ['ask-first', 'answer-source', 'open-repo', 'change-theme'],
      dismissed: false,
    }), stored || '');
    check('stored-no-token', !String(stored).includes('test-token'));

    // Reload: postęp zostaje, panel domknięty; otwarcie panelu pokazuje 4/4.
    await page.reload({ waitUntil: 'domcontentloaded' });
    await waitApp(page);
    check('reload-panel-closed', await page.locator('#tutorial').isHidden());
    await page.click('#open-tutorial');
    await page.waitForSelector('.tutorial-step', { timeout: 10000 });
    await page.waitForTimeout(100);
    const reloaded = await page.evaluate(() => ({
      hidden: document.querySelector('#tutorial').hidden,
      badge: document.querySelector('#tutorial-badge').textContent,
      count: document.querySelector('#tutorial-count').textContent,
    }));
    check('reload-progress', reloaded.badge === '4/4' && reloaded.count === '4 z 4');
    check('reload-panel-opened', !reloaded.hidden);
    await page.click('#tutorial-close');
    await page.waitForTimeout(100);
    check('close-hides-panel', await page.locator('#tutorial').isHidden());

    // ?samouczek=1 wymusza panel mimo dismissed.
    await page.evaluate(() => {
      localStorage.setItem('versus.tutorial.v1', JSON.stringify({ done: [], dismissed: true }));
    });
    await page.goto(`${base}?samouczek=1`, { waitUntil: 'domcontentloaded' });
    await waitApp(page);
    await page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    check('force-open-param', await page.locator('#tutorial').isVisible());
    await page.click('#tutorial-reset');
    await page.waitForTimeout(100);
    check('reset-clears', (await countText(page)) === '0 z 4');
    const resetStored = await page.evaluate(() => localStorage.getItem('versus.tutorial.v1'));
    check('reset-stored', JSON.parse(resetStored || '{}').done?.length === 0);

    // CSP i CLS.
    const csp = await page.evaluate(() => window.__csp || []);
    const cls = await page.evaluate(() => window.__cls || 0);
    report.cspViolations = csp;
    check('csp-violations-zero', csp.length === 0, JSON.stringify(csp));
    check('cls-start', cls < 0.02, String(cls));

    // Sprzątanie pierwszej sesji.
    await context.close();

    // Klawiatura: bez myszy, aktywacja Enterem, Escape.
    const keyboard = await newPage(browser);
    await keyboard.page.goto(base, { waitUntil: 'domcontentloaded' });
    await waitApp(keyboard.page);
    await keyboard.page.focus('#open-tutorial');
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    check('keyboard-toggle-open', await keyboard.page.locator('#tutorial').isVisible());
    await keyboard.page.keyboard.press('Enter');
    check('keyboard-toggle-closed', await keyboard.page.locator('#tutorial').isHidden());
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForSelector('#tutorial:not([hidden])', { timeout: 10000 });
    check('keyboard-toggle-reopen', await keyboard.page.locator('#tutorial').isVisible());
    await keyboard.page.locator('.tutorial-show[data-tour-show="ask-first"]').focus();
    await keyboard.page.keyboard.press('Enter');
    check('keyboard-show-me', (await keyboard.page.evaluate(() => document.activeElement?.id)) === 'input');
    await keyboard.page.keyboard.press('Escape');
    check(
      'keyboard-escape-focus',
      (await keyboard.page.evaluate(() => document.activeElement?.dataset?.tourShow)) === 'ask-first',
    );
    await keyboard.page.focus('#input');
    await keyboard.page.keyboard.type('Pytanie z klawiatury');
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForSelector('.msg.assistant .msg-actions', { timeout: 20000 });
    await keyboard.page.focus('#model-select');
    await keyboard.page.keyboard.press('Home');
    await keyboard.page.keyboard.press('ArrowDown');
    await keyboard.page.waitForTimeout(100);
    check('keyboard-step-model', (await stepState(keyboard.page, 'answer-source')).done);
    await keyboard.page.focus('#open-github');
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForSelector('#github-dialog[open]', { timeout: 10000 });
    await keyboard.page.waitForFunction(() => document.querySelectorAll('.github-entry').length >= 2, { timeout: 15000 });
    check('keyboard-step-repo', (await stepState(keyboard.page, 'open-repo')).done);
    await keyboard.page.keyboard.press('Escape');
    await keyboard.page.focus('#open-settings');
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForSelector('#settings[open]', { timeout: 10000 });
    await keyboard.page.focus('#setting-theme');
    await keyboard.page.keyboard.press('Home');
    await keyboard.page.keyboard.press('ArrowDown');
    await keyboard.page.focus('#save-settings');
    await keyboard.page.keyboard.press('Enter');
    await keyboard.page.waitForTimeout(300);
    check('keyboard-step-theme', (await stepState(keyboard.page, 'change-theme')).done);
    check('keyboard-path-complete', (await countText(keyboard.page)) === '4 z 4', await countText(keyboard.page));
    check(
      'keyboard-focus-visible',
      await keyboard.page.evaluate(() => document.activeElement?.matches(':focus-visible') ?? false),
    );
    const keyboardCsp = await keyboard.page.evaluate(() => window.__csp || []);
    check('keyboard-csp-zero', keyboardCsp.length === 0, JSON.stringify(keyboardCsp));
    await keyboard.context.close();

    // Axe: panel otwarty + podświetlenie, oba motywy, 1280/375/320.
    for (const width of [1280, 375, 320]) {
      for (const theme of ['dark', 'light']) {
        const session = await openFirstVisit(browser, {
          width,
          height: width === 320 ? 800 : width === 375 ? 812 : 900,
          theme,
        });
        await shot(session.page, `panel-${theme}-${width}.jpg`);
        if (width <= 1180) {
          const collapsed = await session.page.evaluate(() => {
            const rect = (selector) => document.querySelector(selector).getBoundingClientRect();
            const panel = document.querySelector('#tutorial');
            const card = document.querySelector('.tutorial-step');
            const composer = rect('#chat-form');
            const scrollers = [panel, ...panel.querySelectorAll('*')].filter((el) => {
              const overflow = getComputedStyle(el).overflowY;
              return overflow === 'auto' || overflow === 'scroll';
            }).length;
            return {
              belowHeader: panel.getBoundingClientRect().top >= rect('.topbar').bottom - 1,
              docWidth: document.documentElement.scrollWidth,
              viewportWidth: document.documentElement.clientWidth,
              panelWidth: panel.scrollWidth,
              panelClient: panel.clientWidth,
              cards: document.querySelectorAll('.tutorial-step').length,
              cardCut:
                !card ||
                card.getBoundingClientRect().bottom > panel.getBoundingClientRect().bottom + 1 ||
                card.scrollHeight > card.clientHeight + 1,
              composerVisible: composer.top >= 0 && composer.bottom <= window.innerHeight + 1,
              scrollers,
              expandExpanded: document.querySelector('#tutorial-expand').getAttribute('aria-expanded'),
              expandHeight: Math.round(rect('#tutorial-expand').height),
              title: card
                ? {
                    scrollWidth: card.querySelector('strong').scrollWidth,
                    clientWidth: card.querySelector('strong').clientWidth,
                    fontSize: parseFloat(getComputedStyle(card.querySelector('strong')).fontSize),
                  }
                : null,
            };
          });
          check(`narrow-${width}-below-header-${theme}`, collapsed.belowHeader);
          check(
            `narrow-${width}-no-horizontal-${theme}`,
            collapsed.docWidth <= collapsed.viewportWidth &&
              collapsed.panelWidth <= collapsed.panelClient,
            JSON.stringify(collapsed),
          );
          check(
            `narrow-${width}-one-card-${theme}`,
            collapsed.cards === 1 && collapsed.expandExpanded === 'false',
            JSON.stringify(collapsed),
          );
          check(
            `narrow-${width}-no-inner-scroll-${theme}`,
            collapsed.scrollers === 0,
            JSON.stringify(collapsed),
          );
          check(
            `narrow-${width}-card-not-cut-${theme}`,
            collapsed.cardCut === false,
            JSON.stringify(collapsed),
          );
          check(`narrow-${width}-composer-${theme}`, collapsed.composerVisible, JSON.stringify(collapsed));
          check(
            `narrow-${width}-title-${theme}`,
            collapsed.title &&
              collapsed.title.scrollWidth <= collapsed.title.clientWidth + 1 &&
              collapsed.title.fontSize >= 12.5,
            JSON.stringify(collapsed.title),
          );
          check(`narrow-${width}-expand-target-${theme}`, collapsed.expandHeight >= 24);

          await session.page.click('#tutorial-expand');
          await session.page.waitForTimeout(120);
          const expanded = await session.page.evaluate(() => {
            const panel = document.querySelector('#tutorial');
            const scrollers = [panel, ...panel.querySelectorAll('*')].filter((el) => {
              const overflow = getComputedStyle(el).overflowY;
              return overflow === 'auto' || overflow === 'scroll';
            }).length;
            return {
              cards: document.querySelectorAll('.tutorial-step').length,
              aria: document.querySelector('#tutorial-expand').getAttribute('aria-expanded'),
              scrollers,
              docWidth: document.documentElement.scrollWidth,
              viewportWidth: document.documentElement.clientWidth,
            };
          });
          check(
            `narrow-${width}-expanded-list-${theme}`,
            expanded.cards === TUTORIAL_STEPS.length && expanded.aria === 'true',
            JSON.stringify(expanded),
          );
          check(
            `narrow-${width}-expanded-no-scroll-${theme}`,
            expanded.scrollers === 0 && expanded.docWidth <= expanded.viewportWidth,
            JSON.stringify(expanded),
          );
          if (theme === 'dark') {
            await runAxe(session.page, `${theme}-${width}-expanded`);
            await shot(session.page, `panel-${theme}-${width}-expanded.jpg`);
          }
          await session.page.click('#tutorial-expand');
          await session.page.waitForTimeout(100);

          await session.page.click('#open-sidebar');
          await session.page.waitForTimeout(220);
          check(
            `narrow-${width}-header-clickable-${theme}`,
            await session.page.evaluate(
              () => document.querySelector('#sidebar').classList.contains('open'),
            ),
          );
          await session.page.click('#close-sidebar');
          await session.page.waitForTimeout(220);
        } else {
          check(
            `wide-${width}-all-cards-${theme}`,
            (await session.page.locator('.tutorial-step').count()) === TUTORIAL_STEPS.length,
          );
        }
        const show = session.page.locator('.tutorial-show[data-tour-show="ask-first"]');
        await show.focus();
        await session.page.keyboard.press('Enter');
        await session.page.waitForTimeout(100);
        const csp = await session.page.evaluate(() => window.__csp || []);
        report.cspViolations.push(...csp);
        check(`csp-${theme}-${width}`, csp.length === 0, JSON.stringify(csp));
        await runAxe(session.page, `${theme}-${width}`);
        if (theme === 'dark' && width === 320) {
          await shot(session.page, 'highlight-dark-320.jpg');
        }
        await session.context.close();
      }
    }

    report.screenshots = screenshots;
    report.consoleErrors = [...new Set(report.consoleErrors)];
    check('console-errors-zero', report.consoleErrors.length === 0, JSON.stringify(report.consoleErrors));
    fs.writeFileSync(path.join(OUT, 'tutorial-report.json'), JSON.stringify(report, null, 2));
    console.log(
      `runs=1 steps=${TUTORIAL_STEPS.length} time=${report.timingMs}ms axe=${Object.values(report.axe).flat().length} csp=${report.cspViolations.length} failed=${report.failures.length}`,
    );
    if (report.failures.length) {
      for (const failure of report.failures) console.error('FAIL', failure);
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
    server.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
