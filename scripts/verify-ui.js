const fs = require('fs');
const path = require('path');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = 'http://127.0.0.1:8089';
const OUT_DIR = '/tmp/ui-shots';
const widths = [
  { width: 375, height: 812 },
  { width: 768, height: 1024 },
  { width: 1024, height: 800 },
];
const views = ['dashboard', 'projects', 'docs', 'features', 'cards', 'board'];

fs.mkdirSync(OUT_DIR, { recursive: true });

(async () => {
  const browser = await webkit.launch({ headless: true });
  const report = [];

  for (const size of widths) {
    const context = await browser.newContext({ viewport: { width: size.width, height: size.height } });
    const page = await context.newPage();
    const consoleErrors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => consoleErrors.push(`PAGEERROR: ${err.message}`));

    await page.goto(BASE, { waitUntil: 'networkidle' });
    await page.waitForSelector('.topbar');
    // Give the initial Promise.allSettled refresh a moment to paint data.
    await page.waitForTimeout(450);

    const navSelector = size.width < 768 ? '.tab-link' : '.side-link';

    for (const view of views) {
      const index = views.indexOf(view);
      await page.locator(navSelector).nth(index).click();
      await page.waitForTimeout(150);
      const shot = path.join(OUT_DIR, `${size.width}-${view}.png`);
      await page.screenshot({ path: shot, fullPage: true });

      const metrics = await page.evaluate(() => {
        const bodyWidth = document.body.scrollWidth;
        const htmlWidth = document.documentElement.scrollWidth;
        const viewportWidth = window.innerWidth;
        const overflowing = [];
        for (const el of document.querySelectorAll('body *')) {
          const rect = el.getBoundingClientRect();
          if (rect.width > 0 && rect.right > viewportWidth + 1) {
            overflowing.push({
              tag: el.tagName,
              cls: String(el.className || '').slice(0, 80),
              right: Math.round(rect.right),
            });
          }
        }
        return {
          bodyWidth,
          htmlWidth,
          viewportWidth,
          horizontalOverflow: Math.max(bodyWidth, htmlWidth) > viewportWidth + 1,
          overflowingCount: overflowing.length,
          overflowingSample: overflowing.slice(0, 8),
        };
      });

      report.push({
        width: size.width,
        height: size.height,
        view,
        screenshot: shot,
        ...metrics,
      });
    }

    report.push({ width: size.width, view: 'console', errors: consoleErrors });
    await context.close();
  }

  await browser.close();
  fs.writeFileSync('/tmp/ui-verify-report.json', JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report.map((r) => ({
    width: r.width,
    view: r.view,
    overflow: r.horizontalOverflow ?? false,
    overflowingCount: r.overflowingCount ?? 0,
    errors: r.errors || [],
  })), null, 2));
})();
