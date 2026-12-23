const fs = require('fs');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8089';
const VIEWS = [
  { route: '/dashboard', name: 'dashboard' },
  { route: '/projects', name: 'projects' },
  { route: '/docs', name: 'docs' },
  { route: '/features', name: 'features' },
  { route: '/board', name: 'board' },
  { route: '/execution', name: 'execution' },
  { route: '/agents', name: 'agents' },
  { route: '/login', name: 'account-login' },
  { route: '/role-templates', name: 'role-templates' },
  { route: '/projects/1', name: 'project-detail' },
];
const WIDTHS = [
  { width: 375, height: 812 },
  { width: 390, height: 844 },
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
        if (msg.type() === 'error' && !msg.text().startsWith('Failed to load resource')) errors.push(msg.text());
      });
      page.on('pageerror', (err) => errors.push(`PAGEERROR: ${err.message}`));

      await page.goto(`${BASE}/#${view.route}`, { waitUntil: 'networkidle' });
      await page.waitForSelector('.page-head h1', { timeout: 8000 });
      await page.waitForTimeout(180);

      const metrics = await page.evaluate(() => {
        const innerWidth = window.innerWidth;
        const scrollSources = [];
        for (const el of document.querySelectorAll('*')) {
          if (el.scrollWidth > innerWidth + 1) {
            scrollSources.push({
              tag: el.tagName,
              cls: String(el.className || '').slice(0, 100),
              scrollWidth: el.scrollWidth,
              clientWidth: el.clientWidth,
            });
          }
        }
        return {
          innerWidth,
          bodyScrollWidth: document.body.scrollWidth,
          htmlScrollWidth: document.documentElement.scrollWidth,
          scrollSources,
          h1: document.querySelector('.page-head h1')?.textContent.trim() ?? '',
        };
      });

      const overflow = metrics.bodyScrollWidth > size.width + 1 || metrics.htmlScrollWidth > size.width + 1 || metrics.scrollSources.length > 0;
      const shot = `/tmp/ui-shots-v04/${size.width}-${view.name}.png`;
      await page.screenshot({ path: shot, fullPage: false });
      report.push({
        width: size.width,
        view: view.name,
        h1: metrics.h1,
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

  fs.writeFileSync('/tmp/ui-verify-v04-report.json', JSON.stringify(report, null, 2));
  console.log(JSON.stringify({
    total: report.length,
    overflowCount: report.filter((r) => r.overflow).length,
    errorViews: report.filter((r) => r.errors.length).map((r) => `${r.width}/${r.view}`),
    failing: report.filter((r) => r.overflow || r.errors.length),
  }, null, 2));
  await browser.close();
})();
