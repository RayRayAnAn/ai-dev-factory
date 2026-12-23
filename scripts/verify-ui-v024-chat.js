import fs from 'node:fs';
import path from 'node:path';
import { webkit } from '/Users/rayray/staging_ai_dev/openhands/node_modules/playwright/index.mjs';

const BASE = 'http://127.0.0.1:8041';
const OUT_DIR = '/private/tmp/project-agent-shots-v024c';
fs.mkdirSync(OUT_DIR, { recursive: true });

const browser = await webkit.launch();
const context = await browser.newContext({ viewport: { width: 375, height: 900 } });
const page = await context.newPage();
await page.goto(`${BASE}/`);
const loginStatus = await page.evaluate(async () => {
  const response = await fetch('/api/accounts/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'prov-smoke-live-a', password: 'ProvisionSmokeA1!' }),
  });
  return response.status;
});
if (loginStatus !== 200) throw new Error(`API login HTTP ${loginStatus}`);

await page.goto(`${BASE}/#/projects/1`);
await page.getByRole('tab', { name: 'Chat' }).click();
const fileInput = page.locator('input[type=file]');
await fileInput.setInputFiles('/tmp/ui-chat-proof.txt');
await page.getByText(/附件 3/).waitFor({ timeout: 15000 });
const selectedBadge = await page.locator('.pill-badge').innerText();
await page.locator('textarea').fill('附件唯一token是什么？只回答该token，不要伪造。');
await page.locator('button[type=submit]').click();
const assistant = page.locator('.chat-bubble.assistant');
await assistant.waitFor({ timeout: 300000 });
const answer = await assistant.innerText();
if (!answer.includes('UI-CHAT-PROOF-QWE')) throw new Error(`leader answer missing proof token: ${answer}`);
await page.screenshot({ path: path.join(OUT_DIR, '375-leader-chat-upload.png'), fullPage: true });
const overflow375 = await page.evaluate(() =>
  Math.max(document.body.scrollWidth, document.documentElement.scrollWidth) - window.innerWidth);

await page.setViewportSize({ width: 768, height: 1000 });
await page.screenshot({ path: path.join(OUT_DIR, '768-leader-chat-upload.png'), fullPage: true });
const overflow768 = await page.evaluate(() =>
  Math.max(document.body.scrollWidth, document.documentElement.scrollWidth) - window.innerWidth);

const uploadCount = await page.locator('.attachment-row').count();
const chatErrorText = (await page.locator('.inline-error').allInnerTexts()).join('|');
const report = {
  route: '/#/projects/1 chat tab',
  loginStatus,
  selectedBadge,
  uploadCount,
  answer: answer.replace(/\n+/g, ' ').trim(),
  overflow375,
  overflow768,
  chatErrors: chatErrorText || null,
  failing: overflow375 > 1 || overflow768 > 1 || uploadCount < 3 ? ['layout_or_upload'] : [],
};
fs.writeFileSync('/tmp/ui-v024c-chat-report.json', JSON.stringify(report, null, 2));
console.log(JSON.stringify(report));
await browser.close();
