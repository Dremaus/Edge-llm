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

const TEXT_SPACING_CSS = `
* {
  line-height: 1.5 !important;
  letter-spacing: 0.12em !important;
  word-spacing: 0.16em !important;
}
p { margin-bottom: 2em !important; }
`;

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
const LONG_CODE = (
  'To długa odpowiedź do testu reflow. '.repeat(24) + '\n\n' +
  '```python\n' +
  'def bardzo_dluga_linia():\n' +
  '    return "' + 'A'.repeat(320) + '"\n' +
  '```\n\n' +
  'Po bloku kodu nadal jest tekst, który musi się zawijać. '.repeat(20)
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

async function handleApi(req, res, url, owner) {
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
  if (pathname.startsWith('/v1/github/') && !owner) {
    return sendJson(res, { error: 'Repozytoria są dostępne tylko dla właściciela', code: 'repos_forbidden' }, 403);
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
    const lower = content.toLowerCase();
    const text = lower.includes('kod') || lower.includes('python') || lower.includes('reflow')
      ? LONG_CODE
      : PROSE;
    return streamAnswer(res, text);
  }
  return sendJson(res, { error: 'not found' }, 404);
}

function startServer(owner = true) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url || '/', 'http://127.0.0.1');
    if (url.pathname === '/test/text-spacing.css') {
      const body = Buffer.from(TEXT_SPACING_CSS, 'utf-8');
      res.writeHead(200, {
        'Content-Type': 'text/css; charset=utf-8',
        'Content-Length': body.length,
        'Cache-Control': 'no-store',
        'Content-Security-Policy': CSP,
      });
      res.end(body);
      return;
    }
    if (url.pathname.startsWith('/v1/') || url.pathname === '/ready') {
      handleApi(req, res, url, owner).catch(() => sendJson(res, { error: 'server error' }, 500));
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
const STATES = ['pairing', 'empty', 'chat', 'settings', 'repos', 'repos-none'];
const MODES = [
  { name: 'base', text200: false, spacing: false },
  { name: 'text200', text200: true, spacing: false },
  { name: 'spacing', text200: false, spacing: true },
];

async function scaleText200(page) {
  await page.evaluate(() => {
    const elements = new Set();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (walker.currentNode.textContent.trim()) elements.add(walker.currentNode.parentElement);
    }
    for (const element of document.querySelectorAll('input, textarea, select, button')) {
      elements.add(element);
    }
    for (const element of elements) {
      if (!(element instanceof HTMLElement)) continue;
      const size = parseFloat(getComputedStyle(element).fontSize);
      if (size > 0) element.style.fontSize = `${size * 2}px`;
    }
  });
}

async function measure(page, state) {
  return page.evaluate((state) => {
    const visible = (element) => {
      if (!element) return false;
      const style = getComputedStyle(element);
      const rect = element.getBoundingClientRect();
      return style.display !== 'none' && style.visibility !== 'hidden' &&
        rect.width > 0 && rect.height > 0 && !element.closest('[hidden]');
    };
    const excluded = (element) => {
      if (element.closest('.sr-only, .skip, .toast')) return true;
      if (element.closest('.code-block, .table-wrap, .github-preview pre')) return true;
      if (element.closest('dialog:not([open])')) return true;
      if (window.innerWidth <= 980 && element.closest('#sidebar') &&
          !document.querySelector('#sidebar').classList.contains('open')) return true;
      return false;
    };
    const controls = [...document.querySelectorAll(
      'button, a[href], select, input:not([type="hidden"]), textarea, summary'
    )].filter(visible).map((element) => {
      const rect = element.getBoundingClientRect();
      return {
        tag: element.tagName.toLowerCase(),
        id: element.id,
        text: (element.getAttribute('aria-label') || element.textContent || '').trim().slice(0, 32),
        w: Math.round(rect.width),
        h: Math.round(rect.height),
      };
    });
    const outside = [...document.querySelectorAll('body *')]
      .filter((element) => visible(element) && !excluded(element))
      .map((element) => {
        const rect = element.getBoundingClientRect();
        return {
          tag: element.tagName.toLowerCase(),
          id: element.id,
          cls: (element.className || '').toString().slice(0, 40),
          left: Math.round(rect.left),
          right: Math.round(rect.right),
        };
      })
      .filter((item) => item.left < -1 || item.right > window.innerWidth + 1)
      .slice(0, 12);
    const codeBlocks = [...document.querySelectorAll('.code-block pre')].map((element) => ({
      overflowX: getComputedStyle(element).overflowX,
      clientWidth: element.clientWidth,
      scrollWidth: element.scrollWidth,
    }));
    const overflow = Math.max(
      document.documentElement.scrollWidth,
      document.body ? document.body.scrollWidth : 0,
    ) > window.innerWidth + 1;
    return {
      width: window.innerWidth,
      height: window.innerHeight,
      overflow,
      overflowWidth: Math.max(document.documentElement.scrollWidth, document.body?.scrollWidth || 0),
      outside,
      smallTargets: controls.filter((item) => item.w < 44 || item.h < 44),
      codeBlocks,
      pairing: !document.querySelector('#pairing').hidden,
      app: !document.querySelector('#app').hidden,
      settingsOpen: Boolean(document.querySelector('#settings[open]')),
      githubOpen: Boolean(document.querySelector('#github-dialog[open]')),
      githubHidden: document.querySelector('#open-github').hidden,
      reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
      styleElements: document.querySelectorAll('style').length,
      cspViolations: window.__csp || [],
    };
  }, state);
}

async function focusInfo(page) {
  await page.keyboard.press('Tab');
  return page.evaluate(() => {
    const element = document.activeElement;
    if (!element || element === document.body) return { tag: 'BODY', visible: false };
    const style = getComputedStyle(element);
    const outline = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 1;
    const shadow = style.boxShadow && style.boxShadow !== 'none';
    return {
      tag: element.tagName.toLowerCase(),
      id: element.id,
      text: (element.getAttribute('aria-label') || element.textContent || '').trim().slice(0, 32),
      outline,
      shadow: Boolean(shadow),
      visible: outline || Boolean(shadow),
    };
  });
}

async function openState(browser, bases, width, height, theme, state, mode) {
  const base = state === 'repos-none' ? bases.ownerless : bases.owner;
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
      localStorage.setItem('versus.device', 'dev-reflow');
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
    if (msg.type() !== 'error') return;
    // 403 statusu repozytoriów jest oczekiwany w wariancie bez zakresu.
    if (state === 'repos-none' && msg.text().includes('403')) return;
    consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => pageErrors.push(err.message));
  page.on('response', (response) => {
    if (response.url() === base) cspHeader = response.headers()['content-security-policy'] || '';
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
    if (state === 'chat') {
      await page.fill('#input', 'reflow: długi kod w Pythonie');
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
    if (state === 'repos-none') {
      if (await page.locator('#open-sidebar').isVisible()) {
        await page.click('#open-sidebar');
        await page.waitForTimeout(250);
      }
    }
  }

  if (mode.text200) {
    await scaleText200(page);
    await page.waitForTimeout(200);
  }
  if (mode.spacing) {
    await page.addStyleTag({ url: '/test/text-spacing.css' });
    await page.waitForTimeout(250);
  }

  const layout = await measure(page, state);
  const screenshot = path.join(OUT, `${width}-${theme}-${mode.name}-${state}.jpg`);
  await page.screenshot({ path: screenshot, type: 'jpeg', quality: 80 });
  const focus = await focusInfo(page);
  const reduced = await page.evaluate(() => {
    const bad = [];
    for (const element of document.querySelectorAll('*')) {
      const style = getComputedStyle(element);
      const durations = [style.animationDuration, style.transitionDuration]
        .flatMap((value) => value.split(',').map((part) => parseFloat(part) || 0));
      if (durations.some((duration) => duration > 0.001)) {
        bad.push(element.tagName.toLowerCase());
      }
    }
    return { matches: matchMedia('(prefers-reduced-motion: reduce)').matches, bad: bad.slice(0, 8) };
  });

  await context.close();
  return { layout, focus, reduced, cspHeader, consoleErrors, pageErrors, screenshot: path.basename(screenshot) };
}

(async () => {
  const owner = await startServer(true);
  const ownerless = await startServer(false);
  const bases = { owner: owner.base, ownerless: ownerless.base };
  const browser = await chromium.launch({ headless: true });
  const report = { generatedAt: new Date().toISOString(), bases, csp: CSP, runs: {} };
  let failed = 0;
  try {
    for (const { width, height } of WIDTHS) {
      for (const theme of THEMES) {
        for (const mode of MODES) {
          for (const state of STATES) {
            const key = `${width}-${theme}-${mode.name}-${state}`;
            const run = await openState(browser, bases, width, height, theme, state, mode);
            const problems = [];
            if (!run.cspHeader.includes("style-src 'self'")) problems.push('missing style-src self');
            if (run.cspHeader.includes("'unsafe-inline'")) problems.push('unsafe-inline present');
            if (run.layout.cspViolations.length) problems.push(`${run.layout.cspViolations.length} csp violation(s)`);
            if (run.layout.styleElements) problems.push(`${run.layout.styleElements} <style> element(s)`);
            if (run.consoleErrors.length) problems.push(`${run.consoleErrors.length} console error(s)`);
            if (run.pageErrors.length) problems.push(`${run.pageErrors.length} page error(s)`);
            if (run.layout.overflow) problems.push(`page overflow ${run.layout.overflowWidth}px`);
            if (run.layout.outside.length) problems.push(`${run.layout.outside.length} element(s) outside viewport`);
            if (run.layout.smallTargets.length) problems.push(`${run.layout.smallTargets.length} target(s) < 44px`);
            if (!run.focus.visible) problems.push(`focus not visible: ${run.focus.tag}#${run.focus.id}`);
            if (!run.reduced.matches) problems.push('reduced-motion media not active');
            if (run.reduced.bad.length) problems.push(`motion durations: ${run.reduced.bad.join(',')}`);
            if (state === 'chat' && !run.layout.codeBlocks.length) problems.push('missing code block');
            if (state === 'chat' && run.layout.codeBlocks.some(
              (block) => !['auto', 'scroll'].includes(block.overflowX) || block.scrollWidth <= block.clientWidth
            )) problems.push('code block does not scroll internally');
            if (state === 'repos-none' && !run.layout.githubHidden) problems.push('github button visible without scope');
            if (state === 'repos' && !run.layout.githubOpen) problems.push('github dialog not open');
            if (state === 'settings' && !run.layout.settingsOpen) problems.push('settings dialog not open');
            if (state === 'pairing' && !run.layout.pairing) problems.push('pairing not visible');
            if (state !== 'pairing' && !run.layout.app) problems.push('app not visible');
            report.runs[key] = { ...run, problems };
            if (problems.length) {
              failed += 1;
              console.log('FAIL', key, JSON.stringify(problems));
            }
          }
        }
      }
    }
    fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 2));
    console.log(`runs=${Object.keys(report.runs).length} failed=${failed}`);
    if (failed) process.exitCode = 1;
  } finally {
    await browser.close();
    owner.server.close();
    ownerless.server.close();
  }
})();
