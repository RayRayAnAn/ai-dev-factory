const fs = require('fs');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8089';
const VIEWS = [
  { route: '/docs-site/', name: 'home' },
  { route: '/docs-site/lifecycle/00-initiation.html', name: 'initiation' },
  { route: '/docs-site/lifecycle/02-architecture.html', name: 'architecture' },
];
const WIDTHS = [
  { width: 375, height: 812 },
  { width: 768, height: 1024 },
];

(async () => {
  fs.mkdirSync('/tmp/ui-shots-v04', { recursive: true });
  const browser = await webkit.launch({ headless: true });
  const report = [];
  for (const size of WIDTHS) {
    for (const view of VIEWS) {
      const context = await browser.newContext({ viewport: size });
      const page = await context.newPage();
      const errors = [];
      page.on('console', (msg) => {
        if (msg.type() === 'error') errors.push(msg.text());
      });
      page.on('pageerror', (err) => errors.push(`PAGEERROR: ${err.message}`));

      await page.goto(`${BASE}${view.route}`, { waitUntil: 'networkidle' });
      await page.waitForTimeout(150);

      const metrics = await page.evaluate(() => {
        const innerWidth = window.innerWidth;
        const scrollSources = [];
        for (const el of document.querySelectorAll('*')) {
          if (el.scrollWidth > innerWidth + 1) {
            scrollSources.push({
              tag: el.tagName,
              cls: String(el.className || '').slice(0, 100),
              scrollWidth: el.scrollWidth,
            });
          }
        }
        return {
          innerWidth,
          bodyScrollWidth: document.body.scrollWidth,
          htmlScrollWidth: document.documentElement.scrollWidth,
          scrollSources,
          title: document.title,
        };
      });
      const overflow = metrics.bodyScrollWidth > size.width + 1 || metrics.htmlScrollWidth > size.width + 1 || metrics.scrollSources.length > 0;
      const shot = `/tmp/ui-shots-v04/${size.width}-docs-${view.name}.png`;
      await page.screenshot({ path: shot, fullPage: false });
      report.push({
        width: size.width,
        view: view.name,
        title: metrics.title,
        overflow,
        bodyScrollWidth: metrics.bodyScrollWidth,
        htmlScrollWidth: metrics.htmlScrollWidth,
        scrollSources: metrics.scrollSources,
        errors,
        shot,
      });
      await context.close();
    }
  }
  console.log(JSON.stringify({
    total: report.length,
    overflowCount: report.filter((r) => r.overflow).length,
    errorViews: report.filter((r) => r.errors.length),
    failing: report.filter((r) => r.overflow || r.errors.length).map((r) => `${r.width}/${r.view}`),
  }, null, 2));
  await browser.close();
})();
