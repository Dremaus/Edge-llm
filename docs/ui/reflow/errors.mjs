import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const WEB = path.join(ROOT, 'server/app/web');
const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)));

const CSP = "default-src 'self'; script-src 'self'; style-src 'self'; " +
  "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; " +
  "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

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

const META = {
  provider: 'nvidia',
  models: {
    auto: 'auto', router: 'nvidia/nemotron-3.5-bolt-e4b',
    main: 'nvidia/nemotron-3-ultra-550b-a55b',
    alt: 'nvidia/nemotron-3.5-super-vl-120b-a12b',
    vision: 'nvidia/nemotron-3.5-super-vl-120b-a12b',
    code: 'poolside/laguna-xs-2.1',
  },
  code_model_enabled: true,
  thinking_models: [],
};
const SETTINGS = { language: 'pl', thinking: 'off', chat_model: 'qwen' };
const READY = { status: 'ok', provider: 'nvidia', configured: true, models: META.models };
const CONVERSATIONS = {
  data: [
    { id: 'c1', title: 'Edge computing w pięciu punktach', created: 1765000000 },
    { id: 'c2', title: 'Testy funkcji dzielącej listę', created: 1764900000 },
  ],
};
const ANSWER = (
  'To jest odpowiedź po ponowieniu. Połączenie działa poprawnie. ' +
  'Możesz kontynuować rozmowę.'
);
const CODE = (
  'Oto funkcja:\n\n```python\n' +
  'def chunks(items, size):\n' +
  '    return [items[i:i + size] for i in range(0, len(items), size)]\n' +
  '```'
);
const REPOS = [{ full_name: 'Dremaus/Versus', private: true }];
const TREE = [{ name: 'README.md', type: 'file', size: 1200 }];
const FILE_TEXT = '# Versus\n\nTestowy plik.\n';

const attempts = new Map();

function sendJson(res, payload, status = 200) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
    'Cache-Control': 'no-store',
    'Content-Security-Policy': CSP,
  });
  res.end(body);
}

function sendStatic(res, name, type) {
  const body = fs.readFileSync(path.join(WEB, name));
  res.writeHead(200, {
    'Content-Type': type,
    'Content-Length': body.length,
    'Cache-Control': 'no-store',
    'Content-Security-Policy': CSP,
  });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    let raw = '';
    req.on('data', (chunk) => { raw += chunk; });
    req.on('end', () => {
      try { resolve(raw ? JSON.parse(raw) : {}); } catch { resolve({}); }
    });
  });
}

function lastUserContent(data) {
  for (const message of [...(data.messages || [])].reverse()) {
    if (message.role !== 'user') continue;
    return typeof message.content === 'string' ? message.content : JSON.stringify(message.content);
  }
  return '';
}

function tokenOf(req) {
  return (req.headers.authorization || '').replace(/^Bearer\s+/i, '');
}

function streamAnswer(res, text, options = {}) {
  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache, no-transform',
    'X-Accel-Buffering': 'no',
    'X-Versus-Model': META.models.main,
    'X-Versus-Route': 'chat',
    'X-Versus-Conversation': 'c1',
    'Content-Security-Policy': CSP,
  });
  for (let index = 0; index < text.length; index += 24) {
    const piece = text.slice(index, index + 24);
    res.write(`data: ${JSON.stringify({ choices: [{ delta: { content: piece } }] })}\n\n`);
    if (options.breakAt && index + piece.length >= options.breakAt) {
      res.end();
      return;
    }
  }
  res.write('data: {"usage":{"prompt_tokens":10,"completion_tokens":20,"total_tokens":30}}\n\n');
  res.write('data: [DONE]\n\n');
  res.end();
}

function increment(key) {
  const value = (attempts.get(key) || 0) + 1;
  attempts.set(key, value);
  return value;
}

async function handleApi(req, res, url) {
  const pathname = url.pathname;
  const token = tokenOf(req);
  if (req.method === 'GET' && pathname === '/ready') return sendJson(res, READY);
  if (req.method === 'GET' && pathname === '/v1/meta') return sendJson(res, META);
  if (req.method === 'GET' && pathname === '/v1/settings') return sendJson(res, SETTINGS);
  if (req.method === 'GET' && pathname === '/v1/models') {
    return sendJson(res, { object: 'list', data: [{ id: 'auto', object: 'model' }] });
  }
  if (req.method === 'GET' && pathname === '/v1/conversations') {
    return sendJson(res, token.includes('empty-conversations') ? { data: [] } : CONVERSATIONS);
  }
  if (req.method === 'GET' && pathname.startsWith('/v1/conversations/')) {
    return sendJson(res, { id: 'c1', title: CONVERSATIONS.data[0].title, messages: [] });
  }
  if (pathname === '/v1/github/status') {
    return sendJson(res, {
      allowed: true, authenticated: true, user: 'owner', mode: 'token',
    });
  }
  if (pathname.startsWith('/v1/github/') && token.includes('repos-forbidden')) {
    return sendJson(res, {
      error: 'Repozytoria są dostępne tylko dla właściciela',
      code: 'repos_forbidden',
    }, 403);
  }
  if (req.method === 'GET' && pathname === '/v1/github/repos') return sendJson(res, { data: REPOS });
  if (req.method === 'GET' && pathname.startsWith('/v1/github/repos/') && pathname.endsWith('/tree')) {
    return sendJson(res, { owner: 'Dremaus', repo: 'Versus', path: '', ref: '', entries: TREE });
  }
  if (req.method === 'GET' && pathname.startsWith('/v1/github/repos/') && pathname.endsWith('/file')) {
    return sendJson(res, { owner: 'Dremaus', repo: 'Versus', ref: '', name: 'README.md', text: FILE_TEXT });
  }
  if (req.method === 'POST' && pathname === '/v1/chat/completions') {
    const data = await readBody(req);
    const content = lastUserContent(data);
    if (content.includes('401')) {
      return sendJson(res, { detail: 'Brak dostępu' }, 401);
    }
    const key = `${token}|${content}`;
    const attempt = increment(key);
    if (content.includes('503') && attempt === 1) {
      return sendJson(res, { error: 'Model jest chwilowo niedostępny. Spróbuj ponownie.', code: 'upstream' }, 503);
    }
    if (content.toLowerCase().includes('timeout') && attempt === 1) {
      return sendJson(res, { error: 'Model nie odpowiedział w czasie.', code: 'timeout' }, 504);
    }
    if (content.toLowerCase().includes('break') && attempt === 1) {
      return streamAnswer(res, CODE.repeat(2), { breakAt: 40 });
    }
    const text = content.toLowerCase().includes('kod') || content.toLowerCase().includes('python')
      ? CODE
      : ANSWER;
    return streamAnswer(res, text);
  }
  return sendJson(res, { error: 'not found' }, 404);
}

function startServer() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url || '/', 'http://127.0.0.1');
    if (url.pathname.startsWith('/v1/') || url.pathname === '/ready') {
      handleApi(req, res, url).catch(() => sendJson(res, { error: 'server error' }, 500));
      return;
    }
    const entry = STATIC.get(url.pathname);
    if (!entry) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('not found');
      return;
    }
    sendStatic(res, entry[0], entry[1]);
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, base: `http://127.0.0.1:${port}/` });
    });
  });
}

const WIDTHS = [{ width: 320, height: 900 }, { width: 1280, height: 900 }];
const THEMES = ['dark', 'light'];
const STATES = ['chat-503', 'chat-timeout', 'chat-break', 'chat-401', 'repos-forbidden', 'offline', 'empty-list'];

async function newPage(browser, base, width, height, theme, state) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    locale: 'pl-PL',
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  });
  const token = state === 'empty-list'
    ? 'empty-conversations'
    : state === 'repos-forbidden'
      ? 'repos-forbidden'
      : `test-${width}-${theme}-${state}`;
  await context.addInitScript(({ theme, token }) => {
    localStorage.setItem('versus.theme', theme);
    localStorage.setItem('versus.token', token);
    localStorage.setItem('versus.device', 'dev-errors');
    window.__csp = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__csp.push({ directive: event.violatedDirective, blocked: event.blockedURI });
    });
  }, { theme, token });
  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return;
    const expectedResource = msg.text().includes('Failed to load resource') &&
      ['chat-503', 'chat-timeout', 'chat-401', 'repos-forbidden', 'offline'].includes(state);
    if (expectedResource) return;
    consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
  await page.waitForTimeout(400);
  return { context, page, token, consoleErrors, pageErrors };
}

async function send(page, text) {
  await page.fill('#input', text);
  await page.click('#send');
}

async function readError(page) {
  return page.evaluate(() => {
    const box = document.querySelector('.msg-error-box');
    return {
      title: box?.querySelector('strong')?.textContent?.trim() || '',
      text: box?.innerText?.replace(/\s+/g, ' ').trim() || '',
      retry: Boolean(document.querySelector('.msg-retry')),
      retryLabel: document.querySelector('.msg-retry')?.getAttribute('aria-label') || '',
      live: document.querySelector('#live-region')?.textContent?.trim() || '',
      input: document.querySelector('#input')?.value || '',
      body: document.body.innerText,
      role: box?.getAttribute('role') || '',
    };
  });
}

async function measure(page) {
  return page.evaluate(() => {
    const controls = [...document.querySelectorAll(
      'button, a[href], select, input:not([type="hidden"]), textarea, summary'
    )].filter((element) => {
      const style = getComputedStyle(element);
      const rect = element.getBoundingClientRect();
      return style.display !== 'none' && style.visibility !== 'hidden' &&
        rect.width > 0 && rect.height > 0;
    }).map((element) => {
      const rect = element.getBoundingClientRect();
      return { tag: element.tagName.toLowerCase(), w: Math.round(rect.width), h: Math.round(rect.height) };
    });
    return {
      overflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) > window.innerWidth + 1,
      smallTargets: controls.filter((item) => item.w < 44 || item.h < 44),
      csp: window.__csp || [],
      styleElements: document.querySelectorAll('style').length,
      pairing: !document.querySelector('#pairing').hidden,
      app: !document.querySelector('#app').hidden,
      pairError: document.querySelector('#pair-error')?.textContent?.trim() || '',
      emptyList: document.querySelector('.empty-conv')?.textContent?.trim() || '',
      githubText: document.querySelector('#github-dialog')?.innerText?.trim() || '',
    };
  });
}

async function runState(browser, bases, width, height, theme, state) {
  const { context, page, token, consoleErrors, pageErrors } = await newPage(
    browser, bases.owner, width, height, theme, state
  );
  let error = null;
  let retryOk = null;
  let restored = null;
  let pairing401 = false;
  let screenshotState = state;

  if (state === 'chat-503' || state === 'chat-timeout' || state === 'chat-break') {
    const prompt = state === 'chat-503' ? '503' : state === 'chat-timeout' ? 'timeout' : 'break';
    await send(page, prompt);
    await page.waitForSelector('.msg-error-box', { timeout: 15000 });
    await page.waitForTimeout(200);
    error = await readError(page);
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
    screenshotState = `${state}-error`;
    await page.click('.msg-retry');
    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 15000 });
    retryOk = (await page.locator('.msg-error-box').count()) === 0;
  }

  if (state === 'chat-401') {
    await send(page, '401');
    await page.waitForSelector('#pairing:not([hidden])', { timeout: 10000 });
    pairing401 = true;
    error = await page.evaluate(() => ({
      title: '',
      text: document.querySelector('#pair-error')?.textContent?.trim() || '',
      retry: false,
      retryLabel: '',
      live: document.querySelector('#live-region')?.textContent?.trim() || '',
      input: '',
      body: document.body.innerText,
      role: document.querySelector('#pair-error')?.getAttribute('role') || '',
    }));
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
    await page.click('details.token-fallback summary');
    await page.fill('#token-value', token);
    await page.click('#token-form button');
    await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
    await page.waitForTimeout(400);
    restored = await page.inputValue('#input');
  }

  if (state === 'repos-forbidden') {
    if (await page.locator('#open-sidebar').isVisible()) {
      await page.click('#open-sidebar');
      await page.waitForTimeout(250);
    }
    await page.click('#open-github');
    await page.waitForSelector('#github-dialog[open]', { timeout: 5000 });
    await page.waitForSelector('.github-empty', { timeout: 5000 });
    await page.waitForTimeout(250);
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
  }

  if (state === 'offline') {
    await context.setOffline(true);
    await page.waitForTimeout(150);
    await send(page, 'offline');
    await page.waitForSelector('.msg-error-box', { timeout: 15000 });
    await page.waitForTimeout(200);
    error = await readError(page);
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
    await context.setOffline(false);
    await page.waitForTimeout(300);
    await page.click('.msg-retry');
    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 15000 });
    retryOk = (await page.locator('.msg-error-box').count()) === 0;
  }

  if (state === 'empty-list') {
    if (await page.locator('#open-sidebar').isVisible()) {
      await page.click('#open-sidebar');
      await page.waitForTimeout(250);
    }
    await page.waitForSelector('.empty-conv', { timeout: 5000 });
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
  }

  if (state === 'chat-503' || state === 'chat-timeout' || state === 'chat-break') {
    // zdjęcie zrobione przed ponowieniem
  } else if (state === 'chat-401') {
    screenshotState = state;
  } else if (state === 'offline') {
    screenshotState = state;
  } else {
    await page.screenshot({
      path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
      type: 'jpeg', quality: 80,
    });
  }

  const layout = await measure(page);
  await context.close();
  return {
    error, retryOk, restored, pairing401, layout, consoleErrors, pageErrors, screenshotState,
  };
}

(async () => {
  const owner = await startServer();
  const bases = { owner: owner.base };
  const browser = await chromium.launch({ headless: true });
  const report = { generatedAt: new Date().toISOString(), base: bases.owner, runs: {} };
  let failed = 0;
  try {
    for (const { width, height } of WIDTHS) {
      for (const theme of THEMES) {
        for (const state of STATES) {
          const key = `${width}-${theme}-${state}`;
          const run = await runState(browser, bases, width, height, theme, state);
          const problems = [];
          if (run.layout.overflow) problems.push('page overflow');
          if (run.layout.smallTargets.length) problems.push('target < 44px');
          if (run.layout.csp.length) problems.push('csp violation');
          if (run.layout.styleElements) problems.push('style element');
          if (run.consoleErrors.length) problems.push(`console: ${run.consoleErrors[0]}`);
          if (run.pageErrors.length) problems.push(`page: ${run.pageErrors[0]}`);
          if (/oops/i.test(run.layout.githubText) || /oops/i.test(run.layout.pairError) ||
              /oops/i.test(run.error?.body || '')) {
            problems.push('Oops in UI');
          }
          if (['chat-503', 'chat-timeout', 'chat-break', 'chat-401', 'offline'].includes(state) &&
              run.error?.role !== 'alert') {
            problems.push('brak role=alert');
          }
          if (state === 'chat-503' && !run.error?.title.includes('Model jest chwilowo')) {
            problems.push(`503 title: ${run.error?.title}`);
          }
          if (state === 'chat-timeout' && !run.error?.title.includes('Przekroczono czas')) {
            problems.push(`timeout title: ${run.error?.title}`);
          }
          if (state === 'chat-break' && !run.error?.title.includes('przerwana')) {
            problems.push(`break title: ${run.error?.title}`);
          }
          if (state === 'offline' && !run.error?.title.includes('Brak połączenia')) {
            problems.push(`offline title: ${run.error?.title}`);
          }
          if (['chat-503', 'chat-timeout', 'chat-break', 'offline'].includes(state)) {
            if (!run.error?.retry) problems.push('brak Ponów');
            if (!run.error?.live) problems.push('brak aria-live');
            if (run.error && !/Ponów/.test(run.error.retryLabel)) problems.push('retry label');
            if (!run.retryOk) problems.push('retry failed');
          }
          if (state === 'chat-401') {
            if (!run.pairing401) problems.push('401 bez parowania');
            if (!run.error?.text.includes('zachowana')) problems.push('401 bez komunikatu o zachowaniu');
            if (run.restored !== '401') problems.push(`401 nie przywrócił tekstu: ${run.restored}`);
          }
          if (state === 'repos-forbidden') {
            const text = run.layout.githubText;
            if (!text.includes('tylko dla właściciela') || !text.includes('repos')) {
              problems.push('403 repos bez zrozumiałego komunikatu');
            }
            if (/Nie udało|awaria|Oops/i.test(text)) problems.push('403 repos brzmi jak awaria');
          }
          if (state === 'empty-list' && !run.layout.emptyList.includes('Historia pojawi')) {
            problems.push('brak komunikatu pustej historii');
          }
          report.runs[key] = { ...run, problems };
          if (problems.length) {
            failed += 1;
            console.log('FAIL', key, JSON.stringify(problems));
          }
        }
      }
    }
    fs.writeFileSync(path.join(OUT, 'errors-report.json'), JSON.stringify(report, null, 2));
    console.log(`runs=${Object.keys(report.runs).length} failed=${failed}`);
    if (failed) process.exitCode = 1;
  } finally {
    await browser.close();
    owner.server.close();
  }
})();
