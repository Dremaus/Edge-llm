const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const axeSource = require('axe-core').source;

const ROOT = path.resolve('docs/ui/logged-in-a11y');
const WIDTHS = [
  { width: 375, height: 812 },
  { width: 1280, height: 900 },
];
const THEMES = ['dark', 'light'];
const STATES = ['empty', 'conversation', 'limit', 'settings', 'repos', 'repos-none'];

function file(width, theme, state) {
  return path.join(ROOT, `${width}-${theme}-${state}.jpg`);
}

async function newPage(browser, port, width, height, theme) {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme,
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  });
  await context.addInitScript(({ theme }) => {
    localStorage.setItem('versus.token', 'test-token');
    localStorage.setItem('versus.device', 'dev-a11y');
    localStorage.setItem('versus.theme', theme);
  }, { theme });
  const page = await context.newPage();
  const errors = [];
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return;
    // 403 statusu repozytoriów jest oczekiwany w wariancie bez zakresu.
    if (port === 8781 && msg.text().includes('403')) return;
    errors.push(msg.text());
  });
  page.on('pageerror', (err) => errors.push('PAGEERROR ' + err.message));
  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#app:not([hidden])', { timeout: 10000 });
  await page.waitForTimeout(350);
  return { context, page, errors };
}

async function shot(page, width, theme, state) {
  const target = file(width, theme, state);
  await page.screenshot({ path: target, type: 'jpeg', quality: 84, fullPage: false });
  return target;
}

async function axe(page) {
  await page.addScriptTag({ content: axeSource });
  const result = await page.evaluate(async () => await axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
  }));
  return result.violations.map((v) => ({
    id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help,
  }));
}

async function layout(page) {
  return page.evaluate(() => {
    const root = document.documentElement;
    const controls = [...document.querySelectorAll('button, a[href], select, input:not([type="hidden"]), textarea, summary')]
      .filter((el) => {
        const style = getComputedStyle(el);
        const rect = el.getBoundingClientRect();
        return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
      })
      .map((el) => {
        const rect = el.getBoundingClientRect();
        return {
          tag: el.tagName.toLowerCase(),
          text: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40),
          w: Math.round(rect.width),
          h: Math.round(rect.height),
        };
      });
    return {
      overflow: root.scrollWidth > window.innerWidth + 1,
      scrollWidth: root.scrollWidth,
      innerWidth: window.innerWidth,
      smallTargets: controls.filter((item) => item.w < 44 || item.h < 44),
    };
  });
}

async function openSidebarIfNeeded(page) {
  if (await page.locator('#open-sidebar').isVisible()) {
    await page.click('#open-sidebar');
    await page.waitForTimeout(250);
  }
}

async function send(page, text) {
  await page.fill('#input', text);
  await page.click('#send');
}

async function main() {
  fs.mkdirSync(ROOT, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const report = { generatedAt: new Date().toISOString(), screenshots: [], errors: [], axe: {}, layout: {}, a11y: {} };

  for (const { width, height } of WIDTHS) {
    for (const theme of THEMES) {
      // empty + repo (owner)
      {
        const { context, page, errors } = await newPage(browser, 8780, width, height, theme);
        report.errors.push(...errors);
        report.screenshots.push(await shot(page, width, theme, 'empty'));
        report.axe[`${width}-${theme}-empty`] = await axe(page);
        report.layout[`${width}-${theme}-empty`] = await layout(page);
        await openSidebarIfNeeded(page);
        await page.click('#open-github');
        await page.waitForSelector('#github-dialog[open]', { timeout: 5000 });
        await page.waitForSelector('.github-entry', { timeout: 5000 });
        await page.waitForTimeout(200);
        report.screenshots.push(await shot(page, width, theme, 'repos'));
        report.axe[`${width}-${theme}-repos`] = await axe(page);
        report.layout[`${width}-${theme}-repos`] = await layout(page);
        await context.close();
      }

      // conversation
      {
        const { context, page, errors } = await newPage(browser, 8780, width, height, theme);
        report.errors.push(...errors);
        await send(page, 'Opowiedz o edge computing');
        await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 15000 });
        await page.waitForTimeout(300);
        report.screenshots.push(await shot(page, width, theme, 'conversation'));
        report.axe[`${width}-${theme}-conversation`] = await axe(page);
        report.layout[`${width}-${theme}-conversation`] = await layout(page);
        await context.close();
      }

      // 429
      {
        const { context, page, errors } = await newPage(browser, 8780, width, height, theme);
        report.errors.push(...errors);
        await send(page, 'Pokaż limit 429');
        await page.waitForSelector('.msg-error-box', { timeout: 15000 });
        report.screenshots.push(await shot(page, width, theme, 'limit'));
        report.axe[`${width}-${theme}-limit`] = await axe(page);
        report.layout[`${width}-${theme}-limit`] = await layout(page);
        await context.close();
      }

      // settings
      {
        const { context, page, errors } = await newPage(browser, 8780, width, height, theme);
        report.errors.push(...errors);
        await openSidebarIfNeeded(page);
        await page.click('#open-settings');
        await page.waitForSelector('#settings[open]', { timeout: 5000 });
        await page.waitForTimeout(150);
        report.screenshots.push(await shot(page, width, theme, 'settings'));
        report.axe[`${width}-${theme}-settings`] = await axe(page);
        report.layout[`${width}-${theme}-settings`] = await layout(page);
        await context.close();
      }

      // repos without scope: przycisk ukryty, brak dialogu
      {
        const { context, page, errors } = await newPage(browser, 8781, width, height, theme);
        report.errors.push(...errors);
        await page.waitForTimeout(300);
        report.screenshots.push(await shot(page, width, theme, 'repos-none'));
        report.axe[`${width}-${theme}-repos-none`] = await axe(page);
        report.layout[`${width}-${theme}-repos-none`] = await layout(page);
        await context.close();
      }
    }
  }

  // Funkcjonalne testy dostępności na 1280 dark.
  {
    const { context, page } = await newPage(browser, 8780, 1280, 900, 'dark');
    await page.evaluate(() => {
      window.__liveMutations = 0;
      const live = document.querySelector('#live-region');
      new MutationObserver(() => { window.__liveMutations += 1; }).observe(live, { childList: true, characterData: true, subtree: true });
    });
    await send(page, 'Opowiedz o edge computing');
    const focusAfterSend = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
    await page.waitForSelector('.msg.assistant .msg-actions', { timeout: 15000 });
    await page.waitForTimeout(300);
    const focusAfterDone = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
    const live = await page.evaluate(() => ({
      mutations: window.__liveMutations,
      text: document.querySelector('#live-region')?.textContent || '',
    }));
    const copyLabel = await page.locator('.msg-action').first().getAttribute('aria-label');
    report.a11y.conversation = { focusAfterSend, focusAfterDone, liveMutations: live.mutations, liveChars: live.text.length, copyLabel };

    // Escape zatrzymuje strumień.
    await send(page, 'Opowiedz o edge computing');
    await page.waitForTimeout(300);
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
    report.a11y.escape = await page.evaluate(() => ({
      stopHidden: document.querySelector('#stop')?.hidden,
      sendDisabled: document.querySelector('#send')?.disabled,
      live: document.querySelector('#live-region')?.textContent || '',
    }));

    // Ponów: 429 -> retry -> focus na stop.
    await send(page, 'Pokaż limit 429');
    await page.waitForSelector('.msg-error-box', { timeout: 15000 });
    await page.click('.msg-retry');
    await page.waitForSelector('#stop:not([hidden])', { timeout: 5000 });
    report.a11y.retryFocus = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
    await page.keyboard.press('Escape');

    // Etykieta kopiowania kodu.
    await send(page, 'Napisz kod w Pythonie');
    await page.waitForSelector('.code-block', { timeout: 15000 });
    report.a11y.codeCopyLabel = await page.locator('.code-copy').first().getAttribute('aria-label');
    await context.close();
  }

  report.errors = [...new Set(report.errors)];
  fs.writeFileSync(path.join(ROOT, 'qa-report.json'), JSON.stringify(report, null, 2));
  console.log('screens', report.screenshots.length, 'errors', report.errors.length);
  const axeBad = Object.entries(report.axe).filter(([, v]) => v.length);
  console.log('axe bad', axeBad.length, JSON.stringify(axeBad.slice(0, 5)));
  const layoutBad = Object.entries(report.layout).filter(([, v]) => v.overflow || v.smallTargets.length);
  console.log('layout bad', layoutBad.length, JSON.stringify(layoutBad.slice(0, 5)));
  console.log('a11y', JSON.stringify(report.a11y));
  await browser.close();
}

main().catch((error) => { console.error(error); process.exit(1); });
