const fs = require('fs');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8011';
const RUN_TAG = Date.now().toString(36);
const WIDTHS = [
  { width: 375, height: 812 },
  { width: 768, height: 1024 },
];

function metricScript() {
  const innerWidth = window.innerWidth;
  const scrollSources = [];
  for (const el of document.querySelectorAll('*')) {
    if (el.scrollWidth > innerWidth + 1) {
      scrollSources.push({ tag: el.tagName, cls: String(el.className || '').slice(0, 90), scrollWidth: el.scrollWidth });
    }
  }
  return {
    innerWidth,
    bodyScrollWidth: document.body.scrollWidth,
    htmlScrollWidth: document.documentElement.scrollWidth,
    scrollSources,
    h1: document.querySelector('.page-head h1')?.textContent.trim() ?? '',
  };
}

(async () => {
  const outDir = '/tmp/ui-shots-v023';
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await webkit.launch({ headless: true });
  const report = [];

  for (const size of WIDTHS) {
    const context = await browser.newContext({ viewport: size });
    const page = await context.newPage();
    const errors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error' && !msg.text().startsWith('Failed to load resource')) errors.push(msg.text());
    });
    page.on('pageerror', (err) => errors.push(`PAGEERROR: ${err.message}`));

    async function capture(name) {
      await page.waitForTimeout(220);
      const metrics = await page.evaluate(metricScript);
      const overflow =
        metrics.bodyScrollWidth > size.width + 1 ||
        metrics.htmlScrollWidth > size.width + 1; // page-level only: intentional input/chip internal clip excluded
      const shot = `${outDir}/${size.width}-${name}.png`;
      await page.screenshot({ path: shot, fullPage: false });
      report.push({ width: size.width, name, h1: metrics.h1, overflow, bodyScrollWidth: metrics.bodyScrollWidth, scrollSources: metrics.scrollSources, errors: [...errors], shot });
    }

    await page.goto(`${BASE}/#/login`, { waitUntil: 'networkidle' });
    await page.waitForSelector('.page-head h1', { timeout: 8000 });
    await capture('login');

    await page.fill('input[placeholder="ray-owner"]', `ui${size.width}o${RUN_TAG}`);
    await page.fill('input[placeholder="Ray 主账号"]', `UI ${size.width} ${RUN_TAG}`);
    await page.fill('input[type="password"]', 'ui-secret-pass');
    await Promise.all([
      page.waitForURL('**/#/projects', { timeout: 8000 }),
      page.click('button:has-text("注册并登录")'),
    ]);
    await page.waitForSelector('.form-toggle-btn', { timeout: 8000 });
    await capture('projects-logged');

    await page.click('button.form-toggle-btn');
    await page.fill('input[placeholder="AI Dev Factory"]', `UI Project ${size.width}`);
    await page.fill('input[placeholder="ai-dev-factory"]', `ui-project-${size.width}-${RUN_TAG}`);
    await Promise.all([
      page.waitForSelector('.entity-card', { timeout: 8000 }),
      page.click('button:has-text("建项目")'),
    ]);
    await capture('project-created');

    await page.goto(`${BASE}/#/role-templates`, { waitUntil: 'networkidle' });
    await page.waitForSelector('.page-head h1', { timeout: 8000 });
    await capture('role-templates');

    const editButton = page.locator('.template-card .card-foot button').first();
    if (await editButton.count()) {
      await editButton.click();
      await capture('role-template-edit');
    }

    await context.close();
  }

  fs.writeFileSync('/tmp/ui-v023-report.json', JSON.stringify(report, null, 2));
  console.log(JSON.stringify({
    total: report.length,
    overflowCount: report.filter((r) => r.overflow).length,
    errorViews: report.filter((r) => r.errors.length).map((r) => `${r.width}/${r.name}`),
    failing: report.filter((r) => r.overflow || r.errors.length).map((r) => `${r.width}/${r.name}`),
    shots: report.map((r) => r.shot),
  }, null, 2));
  await browser.close();
})();
