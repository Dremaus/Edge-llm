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

// Musi odpowiadać UI_CSP z server/app/main.py.
const CSP = "default-src 'self'; script-src 'self'; style-src 'self'; " +
  "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; " +
  "media-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

const STATIC = new Map([
  ['/', ['index.html', 'text/html; charset=utf-8']],
  ['/index.html', ['index.html', 'text/html; charset=utf-8']],
  ['/app.js', ['app.js', 'text/javascript; charset=utf-8']],
  ['/github-access.js', ['github-access.js', 'text/javascript; charset=utf-8']],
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
    auto: 'auto',
    router: 'nvidia/nemotron-3.5-bolt-e4b',
    main: 'nvidia/nemotron-3-ultra-550b-a55b',
    alt: 'nvidia/nemotron-3.5-super-vl-120b-a12b',
    vision: 'nvidia/nemotron-3.5-super-vl-120b-a12b',
    code: 'poolside/laguna-xs-2.1',
  },
  code_model_enabled: true,
  thinking_models: [],
};
const SETTINGS = { language: 'pl', thinking: 'off', chat_model: 'qwen' };
const READY = {
  status: 'ok',
  provider: 'nvidia',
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
  data: [
    { id: 'c1', title: 'Edge computing w pięciu punktach', created: 1765000000 },
    { id: 'c2', title: 'Testy funkcji dzielącej listę', created: 1764900000 },
  ],
};
const PROSE = (
  'Edge computing przenosi część obliczeń blisko źródła danych. ' +
  'Zmniejsza opóźnienie i ogranicza ilość danych wysyłanych do centrum.\n\n' +
  '**Kiedy warto:**\n- urządzenia z ograniczonym łączem,\n' +
  '- przetwarzanie obrazu lub dźwięku na miejscu.'
);
const CODE = (
  'Oto funkcja:\n\n```python\n' +
  'def chunks(items, size):\n' +
  '    return [items[i:i + size] for i in range(0, len(items), size)]\n' +
  '```\n\nTest: `chunks([1, 2, 3], 2)`.'
);
const REPOS = [
  { full_name: 'Dremaus/Versus', private: true },
  { full_name: 'Dremaus/epapug', private: true },
];
const TREE = [
  { name: 'README.md', type: 'file', size: 1200 },
  { name: 'server', type: 'dir' },
];
const FILE_TEXT = '# Versus\n\nTestowy plik repozytorium dla zrzutu.\n'.repeat(12);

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

function streamAnswer(res, text) {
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
  }
  res.write('data: {"usage":{"prompt_tokens":820,"completion_tokens":210,"total_tokens":1030}}\n\n');
  res.write('data: [DONE]\n\n');
  res.end();
}

async function handleApi(req, res, url) {
  const pathname = url.pathname;
  if (req.method === 'GET' && pathname === '/ready') return sendJson(res, READY);
  if (req.method === 'GET' && pathname === '/v1/meta') return sendJson(res, META);
  if (req.method === 'GET' && pathname === '/v1/settings') return sendJson(res, SETTINGS);
  if (req.method === 'GET' && pathname === '/v1/models') {
    return sendJson(res, { object: 'list', data: [{ id: 'auto', object: 'model' }] });
  }
  if (req.method === 'GET' && pathname === '/v1/conversations') return sendJson(res, CONVERSATIONS);
  if (req.method === 'GET' && pathname.startsWith('/v1/conversations/')) {
    return sendJson(res, { id: 'c1', title: CONVERSATIONS.data[0].title, messages: [] });
  }
  if (req.method === 'GET' && pathname === '/v1/github/status') {
    return sendJson(res, { allowed: true, authenticated: true, user: 'owner', mode: 'token' });
  }
  if (req.method === 'GET' && pathname === '/v1/github/repos') return sendJson(res, { data: REPOS });
  if (req.method === 'GET' && pathname.startsWith('/v1/github/repos/') && pathname.endsWith('/tree')) {
    return sendJson(res, {
      owner: 'Dremaus', repo: 'Versus', path: '', ref: '', entries: TREE,
    });
  }
  if (req.method === 'GET' && pathname.startsWith('/v1/github/repos/') && pathname.endsWith('/file')) {
    return sendJson(res, {
      owner: 'Dremaus', repo: 'Versus', ref: '', name: 'README.md', text: FILE_TEXT,
    });
  }
  if (req.method === 'POST' && pathname === '/v1/chat/completions') {
    const data = await readBody(req);
    const content = lastUserContent(data);
    if (content.includes('429') || content.toLowerCase().includes('limit')) {
      return sendJson(res, { error: 'Limit zapytań. Spróbuj później.', code: 'rate_limited' }, 429);
    }
    const text = content.toLowerCase().includes('kod') || content.toLowerCase().includes('python')
      ? CODE
      : PROSE;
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

const WIDTHS = [{ width: 375, height: 812 }, { width: 1280, height: 900 }];
const THEMES = ['dark', 'light'];
const STATES = ['pairing', 'empty', 'conversation', 'settings', 'repos'];

async function openState(browser, base, width, height, theme, state) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    locale: 'pl-PL',
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  });
  const token = state !== 'pairing';
  await context.addInitScript(({ theme, token }) => {
    localStorage.setItem('versus.theme', theme);
    if (token) {
      localStorage.setItem('versus.token', 'test-token');
      localStorage.setItem('versus.device', 'dev-csp');
    }
    window.__csp = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__csp.push({
        directive: event.violatedDirective,
        blocked: event.blockedURI,
        sample: event.sample,
      });
    });
  }, { theme, token });

  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  let cspHeader = '';
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  page.on('response', (response) => {
    if (response.url() === base) {
      cspHeader = response.headers()['content-security-policy'] || '';
    }
  });

  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForTimeout(350);

  if (state === 'pairing') {
    await page.waitForSelector('#pairing:not([hidden])', { timeout: 10000 });
  } else {
    await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
    if (state === 'empty') {
      await page.waitForSelector('#welcome:not([hidden])', { timeout: 5000 });
    }
    if (state === 'conversation') {
      await page.fill('#input', 'Napisz kod w Pythonie');
      await page.click('#send');
      await page.waitForSelector('.code-block', { timeout: 15000 });
      await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 15000 });
    }
    if (state === 'settings') {
      if (await page.locator('#open-sidebar').isVisible()) {
        await page.click('#open-sidebar');
        await page.waitForTimeout(250);
      }
      await page.click('#open-settings');
      await page.waitForSelector('#settings[open]', { timeout: 5000 });
    }
    if (state === 'repos') {
      if (await page.locator('#open-sidebar').isVisible()) {
        await page.click('#open-sidebar');
        await page.waitForTimeout(250);
      }
      await page.click('#open-github');
      await page.waitForSelector('#github-dialog[open]', { timeout: 5000 });
      await page.waitForSelector('.github-entry', { timeout: 5000 });
    }
  }

  await page.waitForTimeout(300);
  const result = await page.evaluate(() => ({
    violations: window.__csp,
    styleElements: document.querySelectorAll('style').length,
    styleAttributes: document.querySelectorAll('[style]').length,
    styleTargets: [...document.querySelectorAll('[style]')].map((element) => ({
      tag: element.tagName.toLowerCase(),
      id: element.id,
      style: element.getAttribute('style'),
    })),
    pairing: !document.querySelector('#pairing').hidden,
    app: !document.querySelector('#app').hidden,
  }));
  await page.screenshot({
    path: path.join(OUT, `${width}-${theme}-${state}.jpg`),
    type: 'jpeg',
    quality: 82,
  });
  await context.close();
  return {
    ...result,
    cspHeader,
    consoleErrors,
    pageErrors,
  };
}

(async () => {
  const { server, base } = await startServer();
  const browser = await chromium.launch({ headless: true });
  const report = { generatedAt: new Date().toISOString(), base, csp: CSP, runs: {} };
  let failed = 0;
  try {
    for (const { width, height } of WIDTHS) {
      for (const theme of THEMES) {
        for (const state of STATES) {
          const key = `${width}-${theme}-${state}`;
          const run = await openState(browser, base, width, height, theme, state);
          const problems = [];
          if (!run.cspHeader.includes("style-src 'self'")) problems.push('missing style-src self');
          if (run.cspHeader.includes("'unsafe-inline'")) problems.push('unsafe-inline present');
          if (run.violations.length) problems.push(`${run.violations.length} csp violation(s)`);
          if (run.styleElements) problems.push(`${run.styleElements} <style> element(s)`);
          if (run.consoleErrors.length) problems.push(`${run.consoleErrors.length} console error(s)`);
          if (run.pageErrors.length) problems.push(`${run.pageErrors.length} page error(s)`);
          report.runs[key] = { ...run, problems };
          if (problems.length) {
            failed += 1;
            console.log('FAIL', key, JSON.stringify(problems));
          }
        }
      }
    }
    fs.writeFileSync(path.join(OUT, 'csp-report.json'), JSON.stringify(report, null, 2));
    console.log(`runs=${Object.keys(report.runs).length} failed=${failed}`);
    if (failed) process.exitCode = 1;
  } finally {
    await browser.close();
    server.close();
  }
})();
