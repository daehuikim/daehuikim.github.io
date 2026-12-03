// Print _site/cv-en.html and _site/cv-ko.html to A4 PDFs with headless Chromium.
const { chromium } = (await import(process.env.PW_PATH || 'playwright')).default ?? (await import(process.env.PW_PATH || 'playwright'));
import { resolve } from 'node:path';

const browser = await chromium.launch();
const page = await browser.newPage();
for (const lang of ['en', 'ko']) {
  await page.goto('file://' + resolve(`_site/cv-${lang}.html`), { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: `_site/cv-${lang}.pdf`, format: 'A4', printBackground: true,
    margin: { top: '14mm', bottom: '14mm', left: '14mm', right: '14mm' } });
  console.log(`wrote _site/cv-${lang}.pdf`);
}
await browser.close();
