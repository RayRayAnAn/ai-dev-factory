const fs = require('fs');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8089';
fs.mkdirSync('/tmp/ui-shots-v04', { recursive: true });

(async () => {
  const browser = await webkit.launch({ headless: true });
  const output = {};
  for (const size of [{ width: 375, height: 812 }, { width: 768, height: 1024 }]) {
    const context = await browser.newContext({ viewport: size });
    const page = await context.newPage();
    const errors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error' && !msg.text().includes('Failed to load resource')) errors.push(msg.text());
    });
    page.on('pageerror', (err) => errors.push(`PAGEERROR: ${err.message}`));

    await page.goto(`${BASE}/#/execution`, { waitUntil: 'networkidle' });
    await page.waitForSelector('.pane-tabs');

    // Chat SSE tab: real streamed local-model answer.
    await page.getByRole('tab', { name: 'Chat SSE' }).click();
    await page.waitForSelector('.chat-pane .pill-badge', { timeout: 8000 });
    await page.waitForTimeout(200);
    const configText = await page.evaluate(() => document.querySelector('.chat-pane')?.textContent ?? '');
    await page.locator('.chat-input-row textarea').fill('只回答一句：Chat SSE 已连通');
    await page.locator('.chat-input-row button[type="submit"]').click();
    await page.waitForFunction(
      () => [...document.querySelectorAll('.chat-bubble.assistant p')].some((p) => (p.textContent || '').trim().length > 0),
      { timeout: 15000 },
    );
    const chatState = await page.evaluate(() => ({
      answer: [...document.querySelectorAll('.chat-bubble.assistant p')].map((p) => (p.textContent || '').trim()),
      reasoningDetails: document.querySelectorAll('.chat-bubble.assistant .reasoning').length,
      errorTexts: [...document.querySelectorAll('.inline-error')].map((x) => (x.textContent || '').trim()),
    }));
    await page.screenshot({ path: `/tmp/ui-shots-v04/${size.width}-chat-response.png`, fullPage: false });

    // Terminal tab: read-only WS commands.
    await page.getByRole('tab', { name: 'Terminal' }).click();
    await page.waitForSelector('.terminal-pane .pill-badge', { timeout: 8000 });
    await page.locator('.terminal-controls button', { hasText: '连接 workspace' }).click();
    await page.waitForSelector('.terminal-controls .btn.btn-compact', { timeout: 8000 });
    await page.locator('.terminal-controls .btn.btn-compact', { hasText: 'git status' }).click();
    await page.waitForFunction(
      () => (document.querySelector('.terminal-log')?.textContent || '').includes('$ git_status'),
      { timeout: 8000 },
    );
    await page.waitForTimeout(300);
    const terminalState = await page.evaluate(() => ({
      log: document.querySelector('.terminal-log')?.textContent ?? '',
      enabledBadge: document.querySelector('.terminal-pane .pill-badge')?.textContent.trim() ?? '',
    }));
    await page.screenshot({ path: `/tmp/ui-shots-v04/${size.width}-terminal-workspace.png`, fullPage: false });

    const metrics = await page.evaluate(() => {
      const innerWidth = window.innerWidth;
      return {
        bodyScrollWidth: document.body.scrollWidth,
        htmlScrollWidth: document.documentElement.scrollWidth,
        overflowElements: [...document.querySelectorAll('*')]
          .filter((el) => el.scrollWidth > innerWidth + 1)
          .map((el) => ({ tag: el.tagName, cls: String(el.className || '').slice(0, 80) })),
      };
    });
    output[size.width] = { configText: configText.slice(0, 200), chatState, terminalState: {
      enabledBadge: terminalState.enabledBadge,
      logHead: terminalState.log.slice(0, 400),
    }, metrics, errors };
    await context.close();
  }
  console.log(JSON.stringify(output, null, 2));
  await browser.close();
})();
