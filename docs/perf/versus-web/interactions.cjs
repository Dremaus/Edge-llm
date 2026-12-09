/* Pomiary Playwright: pierwsze wejście, strumień, długa historia, repo. */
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
const SIDE = args.side || 'before';
const OUT = path.resolve(args.out || path.join(__dirname, 'raw', SIDE));
const RUNS = Number(args.runs || 5);
const FORMS = (args.forms || 'mobile,desktop').split(',');
const FORMATS = {
  mobile: { viewport: { width: 412, height: 823 }, deviceScaleFactor: 1.75, isMobile: true, hasTouch: true },
  desktop: { viewport: { width: 1350, height: 940 }, deviceScaleFactor: 1, isMobile: false, hasTouch: false },
};

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function median(values) {
  const sorted = values.filter((value) => Number.isFinite(value)).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function p95(values) {
  const sorted = values.filter((value) => Number.isFinite(value)).sort((a, b) => a - b);
  if (!sorted.length) return null;
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))];
}

async function openPage(browser, form) {
  const context = await browser.newContext({
    ...FORMATS[form],
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  });
  const page = await context.newPage();
  await page.addInitScript(() => {
    const obs = { fcp: null, lcp: null, long: [], events: [], raf: [], rafOn: false };
    window.__perfObs = obs;
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) obs.fcp = entry.startTime;
      }).observe({ type: 'paint', buffered: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) obs.lcp = entry.startTime;
      }).observe({ type: 'largest-contentful-paint', buffered: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) obs.long.push(entry.duration);
      }).observe({ type: 'longtask', buffered: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          obs.events.push({ duration: entry.duration, name: entry.name });
        }
      }).observe({ type: 'event', durationThreshold: 16, buffered: true });
    } catch {}
    const frame = (now) => {
      if (!obs.rafOn) return;
      obs.raf.push(now);
      requestAnimationFrame(frame);
    };
    window.__perfStartRaf = () => {
      obs.rafOn = true;
      obs.raf.length = 0;
      requestAnimationFrame(frame);
    };
    window.__perfStopRaf = () => {
      obs.rafOn = false;
    };
  });
  return { context, page };
}

async function goto(page, state) {
  await page.goto(`${BASE}/?perf=${state}`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#app:not([hidden])', { timeout: 15000 });
}

async function firstEntry(page) {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0];
    const resources = performance.getEntriesByType('resource').map((entry) => ({
      name: entry.name.split('/').pop(),
      initiator: entry.initiatorType,
      transfer: entry.transferSize,
      encoded: entry.encodedBodySize,
      decoded: entry.decodedBodySize,
    }));
    return {
      fcp: window.__perfObs.fcp,
      lcp: window.__perfObs.lcp,
      domContentLoaded: nav?.domContentLoadedEventEnd ?? null,
      load: nav?.loadEventEnd ?? null,
      resources,
      nodes: document.querySelectorAll('*').length,
      heap: performance.memory?.usedJSHeapSize ?? null,
    };
  });
}

async function runEmpty(browser, form) {
  const { context, page } = await openPage(browser, form);
  try {
    await goto(page, 'empty');
    await sleep(400);
    return await firstEntry(page);
  } finally {
    await context.close();
  }
}

async function runStream(browser, form, expectedWords) {
  const { context, page } = await openPage(browser, form);
  try {
    await goto(page, 'stream');
    await page.evaluate(() => {
      window.__perfStartRaf();
      window.__perfObs.events.length = 0;
      window.__perfObs.long.length = 0;
    });
    await page.fill('#input', 'PERF_STREAM');
    const start = Date.now();
    await page.evaluate(() => {
      window.__perfStreamStart = performance.now();
    });
    await page.keyboard.press('Enter');

    const clicks = form === 'mobile' ? [180, 320, 460, 600] : [620, 720, 820, 920];
    for (const round of [0, 1, 2]) {
      await sleep(240);
      const x = clicks[round % clicks.length];
      const y = 320 + round * 40;
      await page.mouse.click(x, y);
      await page.mouse.wheel(0, round % 2 ? -180 : 180);
    }

    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 30000 });
    const elapsed = Date.now() - start;
    const data = await page.evaluate(() => {
      window.__perfStopRaf();
      const text = [...document.querySelectorAll('.msg.assistant .msg-text')].pop()?.innerText || '';
      const frames = window.__perfObs.raf;
      const gaps = frames.slice(1).map((value, index) => value - frames[index]);
      const events = window.__perfObs.events.map((entry) => entry.duration);
      const long = window.__perfObs.long;
      return {
        elapsed: performance.now() - window.__perfStreamStart,
        text,
        tokens: text.trim() ? text.trim().split(/\s+/).length : 0,
        chars: text.length,
        complete: text.includes('KONIEC_STREAM_9931'),
        events,
        long,
        gaps,
        nodes: document.querySelectorAll('*').length,
        heap: performance.memory?.usedJSHeapSize ?? null,
      };
    });
    return {
      ...data,
      expectedWords,
      wallMs: elapsed,
      tokensPerSecond: expectedWords / (data.elapsed / 1000),
      maxEvent: Math.max(0, ...data.events),
      p95Event: p95(data.events),
      longTotal: data.long.reduce((sum, value) => sum + Math.max(0, value - 50), 0),
      longMax: Math.max(0, ...data.long),
      frameMax: Math.max(0, ...data.gaps),
      frameP95: p95(data.gaps),
      droppedFrames: data.gaps.filter((gap) => gap > 50).length,
    };
  } finally {
    await context.close();
  }
}

async function runLong(browser, form) {
  const { context, page } = await openPage(browser, form);
  try {
    await page.goto(`${BASE}/?perf=long`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(
      () => document.querySelectorAll('.msg').length >= 200,
      { timeout: 30000 },
    );
    const loaded = await page.evaluate(() => ({
      readyMs: performance.now(),
      nodes: document.querySelectorAll('*').length,
      heap: performance.memory?.usedJSHeapSize ?? null,
      scrollHeight: document.querySelector('.messages')?.scrollHeight ?? 0,
      messages: document.querySelectorAll('.msg').length,
    }));
    await page.evaluate(() => {
      window.__perfStartRaf();
      window.__perfObs.long.length = 0;
      const el = document.querySelector('.messages');
      el.style.scrollBehavior = 'auto';
    });
    const scroll = await page.evaluate(async () => {
      const el = document.querySelector('.messages');
      const max = el.scrollHeight - el.clientHeight;
      const frame = () => new Promise((resolve) => requestAnimationFrame(resolve));
      const started = performance.now();
      for (let index = 0; index <= 30; index += 1) {
        el.scrollTop = (max * index) / 30;
        await frame();
      }
      for (let index = 30; index >= 0; index -= 1) {
        el.scrollTop = (max * index) / 30;
        await frame();
      }
      return { ms: performance.now() - started };
    });
    const after = await page.evaluate(() => {
      window.__perfStopRaf();
      const frames = window.__perfObs.raf;
      const gaps = frames.slice(1).map((value, index) => value - frames[index]);
      return {
        nodes: document.querySelectorAll('*').length,
        heap: performance.memory?.usedJSHeapSize ?? null,
        long: window.__perfObs.long,
        gaps,
        atBottom: Math.abs(
          document.querySelector('.messages').scrollHeight -
            document.querySelector('.messages').scrollTop -
            document.querySelector('.messages').clientHeight,
        ) < 2,
      };
    });
    return {
      ...loaded,
      scrollMs: scroll.ms,
      scrollLongTotal: after.long.reduce((sum, value) => sum + Math.max(0, value - 50), 0),
      scrollLongMax: Math.max(0, ...after.long),
      scrollFrameMax: Math.max(0, ...after.gaps),
      scrollDropped: after.gaps.filter((gap) => gap > 50).length,
      nodesAfter: after.nodes,
      heapAfter: after.heap,
      atBottom: after.atBottom,
    };
  } finally {
    await context.close();
  }
}

async function runRepo(browser, form) {
  const { context, page } = await openPage(browser, form);
  try {
    await page.goto(`${BASE}/?perf=repo`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(
      () => document.querySelectorAll('.github-entry').length >= 40,
      { timeout: 20000 },
    );
    return await page.evaluate(() => ({
      readyMs: performance.now(),
      entries: document.querySelectorAll('.github-entry').length,
      repos: document.querySelectorAll('#github-repo option').length,
      nodes: document.querySelectorAll('*').length,
      heap: performance.memory?.usedJSHeapSize ?? null,
    }));
  } finally {
    await context.close();
  }
}

async function perfMeta() {
  const response = await fetch(`${BASE}/perf/meta`);
  return response.json();
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const meta = await perfMeta();
  const browser = await chromium.launch({
    headless: true,
    args: ['--enable-precise-memory-info', '--no-sandbox', '--disable-dev-shm-usage'],
  });
  const runs = [];
  try {
    for (const form of FORMS) {
      for (let run = 1; run <= RUNS; run += 1) {
        const empty = await runEmpty(browser, form);
        const stream = await runStream(browser, form, meta.streamWords);
        const long = await runLong(browser, form);
        const repo = await runRepo(browser, form);
        const item = { form, run, empty, stream, long, repo };
        runs.push(item);
        console.log(
          `${SIDE} ${form} ${run}/${RUNS}: empty fcp=${Math.round(empty.fcp)} | stream ${Math.round(stream.tokensPerSecond)} tok/s inp=${Math.round(stream.maxEvent)}ms | long ${Math.round(long.readyMs)}ms scroll=${Math.round(long.scrollMs)}ms heap=${Math.round(long.heap / 1024)}KB | repo ${Math.round(repo.readyMs)}ms`,
        );
        await sleep(250);
      }
    }
  } finally {
    await browser.close();
  }

  const medians = {};
  for (const form of FORMS) {
    const items = runs.filter((item) => item.form === form);
    medians[form] = {
      emptyFcp: median(items.map((item) => item.empty.fcp)),
      emptyLcp: median(items.map((item) => item.empty.lcp)),
      jsTransfer: median(items.map((item) => item.empty.resources.filter((r) => r.name.endsWith('.js')).reduce((sum, r) => sum + r.transfer, 0))),
      cssTransfer: median(items.map((item) => item.empty.resources.filter((r) => r.name.endsWith('.css')).reduce((sum, r) => sum + r.transfer, 0))),
      jsDecoded: median(items.map((item) => item.empty.resources.filter((r) => r.name.endsWith('.js')).reduce((sum, r) => sum + r.decoded, 0))),
      cssDecoded: median(items.map((item) => item.empty.resources.filter((r) => r.name.endsWith('.css')).reduce((sum, r) => sum + r.decoded, 0))),
      streamTokensPerSecond: median(items.map((item) => item.stream.tokensPerSecond)),
      streamMaxEvent: median(items.map((item) => item.stream.maxEvent)),
      streamP95Event: median(items.map((item) => item.stream.p95Event)),
      streamLongTotal: median(items.map((item) => item.stream.longTotal)),
      streamFrameP95: median(items.map((item) => item.stream.frameP95)),
      streamDropped: median(items.map((item) => item.stream.droppedFrames)),
      streamNodes: median(items.map((item) => item.stream.nodes)),
      streamHeap: median(items.map((item) => item.stream.heap)),
      streamComplete: items.every((item) => item.stream.complete),
      longReadyMs: median(items.map((item) => item.long.readyMs)),
      longNodes: median(items.map((item) => item.long.nodes)),
      longHeap: median(items.map((item) => item.long.heap)),
      longScrollMs: median(items.map((item) => item.long.scrollMs)),
      longScrollLongTotal: median(items.map((item) => item.long.scrollLongTotal)),
      longScrollFrameMax: median(items.map((item) => item.long.scrollFrameMax)),
      longScrollDropped: median(items.map((item) => item.long.scrollDropped)),
      repoReadyMs: median(items.map((item) => item.repo.readyMs)),
      repoNodes: median(items.map((item) => item.repo.nodes)),
      repoHeap: median(items.map((item) => item.repo.heap)),
    };
  }
  fs.writeFileSync(
    path.join(OUT, '..', `interactions-${SIDE}.json`),
    JSON.stringify({ side: SIDE, base: BASE, runs: RUNS, meta, medians, raw: runs }, null, 2),
  );
  console.log(`zapisano ${path.join(OUT, '..', `interactions-${SIDE}.json`)}`);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
