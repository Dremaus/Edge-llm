/* Lighthouse 5x per state/form. Uruchamiać z NODE_PATH wskazującym moduły QA. */
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const chromeLauncher = require('chrome-launcher');
const lighthouseModule = require('lighthouse');
const lighthouse = lighthouseModule.default || lighthouseModule;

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
const QA = process.env.VERSUS_QA_MODULES;
const CHROME = process.env.CHROME_PATH;
const STATES = (args.states || 'pairing,empty,long,repo').split(',');
const FORMS = (args.forms || 'mobile,desktop').split(',');

if (!QA) throw new Error('Ustaw VERSUS_QA_MODULES');
if (!CHROME) throw new Error('Ustaw CHROME_PATH');

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function median(values) {
  const sorted = values.filter((value) => Number.isFinite(value)).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function summarize(items) {
  const metrics = ['score', 'fcp', 'lcp', 'tbt', 'cls', 'si', 'tti', 'bytes', 'jsBytes', 'cssBytes', 'jsDecoded', 'cssDecoded'];
  return Object.fromEntries(
    metrics.map((metric) => [metric, median(items.map((item) => item[metric]))]),
  );
}

async function audit(url, form, desktopConfig) {
  const chrome = await chromeLauncher.launch({
    chromePath: CHROME,
    chromeFlags: ['--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'],
  });
  try {
    const base = { extends: 'lighthouse:default', settings: { onlyCategories: ['performance'] } };
    const config = form === 'desktop'
      ? { ...desktopConfig, settings: { ...desktopConfig.settings, onlyCategories: ['performance'] } }
      : base;
    const result = await lighthouse(url, { port: chrome.port, output: 'json', logLevel: 'error' }, config);
    return result.lhr;
  } finally {
    await chrome.kill();
  }
}

function compact(lhr, form, state, run) {
  const audits = lhr.audits || {};
  const requests = audits['network-requests']?.details?.items || [];
  const byType = (type) => requests.filter((item) => String(item.resourceType).toLowerCase() === type);
  const sum = (items, key) => items.reduce((total, item) => total + (Number(item[key]) || 0), 0);
  const js = byType('script');
  const css = byType('stylesheet');
  return {
    form,
    state,
    run,
    score: Math.round((lhr.categories?.performance?.score || 0) * 1000) / 10,
    fcp: audits['first-contentful-paint']?.numericValue ?? null,
    lcp: audits['largest-contentful-paint']?.numericValue ?? null,
    tbt: audits['total-blocking-time']?.numericValue ?? null,
    cls: audits['cumulative-layout-shift']?.numericValue ?? null,
    si: audits['speed-index']?.numericValue ?? null,
    tti: audits['interactive']?.numericValue ?? null,
    bytes: audits['total-byte-weight']?.numericValue ?? null,
    jsBytes: sum(js, 'transferSize'),
    cssBytes: sum(css, 'transferSize'),
    jsDecoded: sum(js, 'resourceSize'),
    cssDecoded: sum(css, 'resourceSize'),
    requests: requests.length,
    url: lhr.finalDisplayedUrl || lhr.finalUrl || null,
    userAgent: lhr.environment?.hostUserAgent || null,
  };
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const desktopConfig = (
    await import(
      pathToFileURL(path.join(QA, 'node_modules/lighthouse/core/config/desktop-config.js')).href
    )
  ).default;

  const runs = [];
  for (const form of FORMS) {
    for (const state of STATES) {
      const url = `${BASE}/?perf=${state}`;
      for (let run = 1; run <= RUNS; run += 1) {
        const lhr = await audit(url, form, desktopConfig);
        fs.writeFileSync(
          path.join(OUT, `${form}-${state}-${run}.json`),
          JSON.stringify(lhr),
        );
        const item = compact(lhr, form, state, run);
        runs.push(item);
        console.log(
          `${SIDE} ${form} ${state} ${run}/${RUNS}: score=${item.score} lcp=${Math.round(item.lcp)} tbt=${Math.round(item.tbt)} bytes=${item.bytes}`,
        );
        await sleep(300);
      }
    }
  }

  const summary = {};
  for (const form of FORMS) {
    summary[form] = {};
    for (const state of STATES) {
      const items = runs.filter((item) => item.form === form && item.state === state);
      summary[form][state] = { runs: items.length, median: summarize(items), raw: items };
    }
  }
  fs.writeFileSync(path.join(OUT, '..', `${SIDE}.json`), JSON.stringify({ side: SIDE, base: BASE, runs: RUNS, summary }, null, 2));
  console.log(`zapisano ${path.join(OUT, '..', `${SIDE}.json`)}`);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
