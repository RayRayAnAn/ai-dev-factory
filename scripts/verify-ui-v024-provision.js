const fs = require('fs');
const { webkit } = require('/Users/rayray/staging_ai_dev/openhands/node_modules/playwright');

const BASE = process.env.BASE_URL || 'http://127.0.0.1:8041';
const OUT = '/private/tmp/project-agent-shots-v024';
fs.mkdirSync(OUT, { recursive: true });
const WIDTHS = [{ width: 375, height: 812 }, { width: 768, height: 1024 }];

function metricScript() {
  const innerWidth = window.innerWidth;
  return {
    h1: document.querySelector('.page-head h1')?.textContent.trim() ?? '',
    bodyScrollWidth: document.body.scrollWidth,
    htmlScrollWidth: document.documentElement.scrollWidth,
  };
}

(async () => {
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
      await page.waitForTimeout(250);
      const metrics = await page.evaluate(metricScript);
      const overflow = metrics.bodyScrollWidth > size.width + 1 || metrics.htmlScrollWidth > size.width + 1;
      const shot = `${OUT}/${size.width}-${name}.png`;
      await page.screenshot({ path: shot, fullPage: false });
      report.push({ width: size.width, name, h1: metrics.h1, overflow,
        bodyScrollWidth: metrics.bodyScrollWidth, htmlScrollWidth: metrics.htmlScrollWidth,
        errors: [...errors], shot });
    }

    const login = await page.request.post(`${BASE}/api/accounts/login`, {
      data: { username: 'prov-smoke-live-a', password: 'ProvisionSmokeA1!' },
    });
    if (!login.ok()) throw new Error(`API login failed ${login.status()}`);

    await page.goto(`${BASE}/#/projects`, { waitUntil: 'networkidle' });
    await page.waitForSelector('.entity-card', { timeout: 10000 });
    await capture('projects');

    const cardLink = page.locator('.entity-card .btn.btn-ghost:has-text("打开 workspace")').first();
    await cardLink.click();
    await page.waitForURL(/projects\/1/, { timeout: 10000 });
    await page.waitForSelector('.pane-tab', { timeout: 8000 });

    await page.click('button.pane-tab:has-text("团队")');
    await capture('team-registry');

    const provisionButton = page.locator('button:has-text("真实创建 Hermes Profiles")');
    if (!(await provisionButton.count())) throw new Error('provision button missing on team tab');
    await provisionButton.click();
    await page.waitForTimeout(900);
    const text = await page.locator('.card .muted').allTextContents();
    if (!text.some((line) => line.includes('已provision') || line.includes('Provision失败'))) {
      throw new Error(`provision UI result text missing: ${text.join(' | ')}`);
    }
    await capture('team-provision');

    await context.close();
  }
  fs.writeFileSync('/tmp/ui-v024-provision-report.json', JSON.stringify(report, null, 2));
  console.log(JSON.stringify({
    total: report.length,
    overflowCount: report.filter((r) => r.overflow).length,
    errorViews: report.filter((r) => r.errors.length).map((r) => `${r.width}/${r.name}`),
    failing: report.filter((r) => r.overflow || r.errors.length).map((r) => `${r.width}/${r.name}`),
    shots: report.map((r) => r.shot),
  }, null, 2));
  await browser.close();
})();
